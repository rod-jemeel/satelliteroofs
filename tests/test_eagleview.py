"""Optional public PDF integration tests and offline adapter regressions."""
import os
from pathlib import Path

import pytest
from reportlab.pdfgen.canvas import Canvas

from rr.documents import inspect_pdf
from rr.estimates import calculate

FIELDS = ('roof_area', 'facet_pitch', 'ridge_length', 'hip_length', 'ridge_hip_length',
          'valley_length', 'rake_length', 'eave_length', 'step_flashing_length')
EXTRA = ('facet_count', 'drip_edge_length', 'flashing_length')
SAMPLES = [
    ('Small', '3978 4/12 64 229 293 90 4 324 39', '18 328 3'),
    ('Med', '3915 6/12 70 349 419 184 35 439 102', '44 474 122'),
    ('Lg', '6788 10/12 120 315 435 288 114 276 16', '26 390 3'),
]


@pytest.mark.skipif(not os.environ.get('EAGLEVIEW_DIR'), reason='See docs/eagleview.md for public samples')
@pytest.mark.parametrize('size,expected,extra', SAMPLES)
def test_premium_upload_and_worker(size, expected, extra):
    from fastapi.testclient import TestClient
    from rr.main import app
    from rr.db import Base, engine
    from test_worker import worker

    path = Path(os.environ['EAGLEVIEW_DIR']) / f'Sample-Premium-Roof-Report-{size}.pdf'
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as client:
        client.headers['x-roofready-internal'] = 'test-internal'
        client.headers['x-csrf-token'] = client.get('/api/v1/session').json()['csrf']
        client.headers['origin'] = 'http://127.0.0.1:3210'
        project = client.post('/api/v1/projects', json={'name': size, 'address': ''}).json()
        url = '/api/v1/projects/' + project['id']
        upload = client.post(url+'/documents', files={'file': (path.name, path.read_bytes(), 'application/pdf')})
        assert upload.status_code == 202
        worker.run_job(worker.claim())
        run = client.get('/api/v1/extractions/'+upload.json()['extraction_run_id']).json()
        assert run['status'] == 'needs_review', run.get('error')
        data = run['data']
        assert data['support'] == 'eagleview_premium_v1'
        assert [i['code'] for i in data['issues']] == ['premium_scope']
        obs = client.get(url+'/observations').json()
        assert len(obs) == len(FIELDS)
        assert {o['field']: o['value'] for o in obs} == dict(zip(FIELDS, expected.split()))
        assert {o['field']: o['value'] for o in data['provider_measurements']} == dict(zip(EXTRA, extra.split()))
        for item in obs + data['provider_measurements']:
            assert item['review_status'] == 'unreviewed'
            assert item['quality'] == 'source_supported'
            assert item['evidence']
            for evidence in item['evidence']:
                page = data['pages'][evidence['page_number']-1]
                tokens = {t['id']: t['text'] for t in page['tokens']}
                snippet = ' '.join(tokens[k] for k in evidence['token_ids'])
                assert item['value'] in snippet.replace(',', '')
                assert 'Longitude' not in snippet and 'Latitude' not in snippet
                assert all(0 <= n <= 1 for n in evidence['bbox_normalized'])
        m = {o['field']: o for o in obs}
        assert m['roof_area']['area_basis'] == 'sloped_surface'
        assert not m['roof_area']['waste_included']
        assert {e['page_number'] for e in m['rake_length']['evidence']} == {1, 5, 9}
        estimate = calculate(m, {})
        assert {i['code'] for i in estimate['issues']} == {'missing_headwall_length', 'missing_penetration_count'}


def test_premium_columns_footnotes_and_mismatches(tmp_path):
    path = tmp_path / 'columns.pdf'
    c = Canvas(str(path))
    for i, line in enumerate(['EagleView Premium Report', 'Total Roof Area =1,125 sq ft',
                              'Lengths, Areas and Pitches', 'Total Area = 1,100 sq ft',
                              'Total Ridges/Hips =51 ft', 'Ridges = 20 ft   Hips = 30 ft',
                              'Eaves/Starter** = 96 ft   Step flashing = 11 ft',
                              'Total Roof Facets = 4   Predominant Pitch = 7/12']):
        c.drawString(40, 740-i*20, line)
    c.save()
    data = inspect_pdf(path)
    obs = {o['field']: o for o in data['observations']}
    assert obs['step_flashing_length']['raw_text'] == 'Step flashing = 11 ft'
    assert obs['facet_pitch']['value'] == '7/12'
    assert obs['eave_length']['value'] == '96'
    assert obs['ridge_hip_length']['quality'] == 'conflicting'
    assert {'incomplete_premium','conflicting_roof_area','ridge_hip_mismatch'} <= {i['code'] for i in data['issues']}


def test_provider_name_alone_keeps_generic_parser(tmp_path):
    path = tmp_path / 'other.pdf'
    c = Canvas(str(path))
    c.drawString(40, 740, 'EagleView Premium Report')
    c.drawString(40, 720, 'Total area: 1200 sq ft')
    c.save()
    data = inspect_pdf(path)
    assert data['support'] == 'generic_unvalidated'
    assert data['observations'][0]['area_basis'] == 'unknown'
