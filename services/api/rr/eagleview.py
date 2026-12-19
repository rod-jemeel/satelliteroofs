"""Native-text EagleView Premium summaries. No page numbers or sample values assumed."""
import re
from bisect import bisect_right
from decimal import Decimal
from hashlib import sha256
from .measurements import normalize

# Keep combined and component measurements separate for reconciliation.
_LABELS = {
    'total roof area': ('roof_area', 'ft2'),
    'total area': ('roof_area', 'ft2'),
    'predominant pitch': ('facet_pitch', 'pitch'),
    'ridges/hips': ('ridge_hip_length', 'ft'),
    'ridges': ('ridge_length', 'ft'),
    'hips': ('hip_length', 'ft'),
    'valleys': ('valley_length', 'ft'),
    'rakes': ('rake_length', 'ft'),
    'eaves/starter': ('eave_length', 'ft'),
    'eaves': ('eave_length', 'ft'),
    'step flashing': ('step_flashing_length', 'ft'),
    # Report-only quantities are not interchangeable with assembly inputs.
    'flashing': ('flashing_length', 'ft'),
    'total roof facets': ('facet_count', 'count'),
    'drip edge (eaves + rakes)': ('drip_edge_length', 'ft'),
}
_LABEL = '|'.join(map(re.escape, _LABELS))
_VALUE = re.compile(
    rf'(?<![\w/])(?P<label>{_LABEL})\*{{0,2}}\s*=\s*'
    r'(?P<number>\d[\d,]*(?:\.\d+)?(?:\s*/\s*\d+)?)'
    r'(?:\s+(?P<unit>sq ft|ft))?(?![\w/]|[.,]\d|\s*/)', re.I)
_EXTRA = {'flashing_length', 'facet_count', 'drip_edge_length'}


def _rows(page):
    # Superscript footnotes can shift a word across a rounded 3pt grid boundary.
    words = sorted((t for t in page['tokens'] if t['upright']), key=lambda t: t['bbox'][1])
    row = []
    for token in words:
        top = token['bbox'][1] * page['height']
        if row and top - start > 2:
            yield sorted(row, key=lambda t: t['bbox'][0])
            row = []
        if not row:
            start = top
        row.append(token)
    if row:
        yield sorted(row, key=lambda t: t['bbox'][0])


def _read(page):
    for row in _rows(page):
        raw = ' '.join(t['text'] for t in row)
        offsets = [0]
        for token in row:
            offsets.append(offsets[-1] + len(token['text']) + 1)
        for match in _VALUE.finditer(raw):
            field, unit = _LABELS[match['label'].lower()]
            if (match['unit'] or '').lower() != {'ft2': 'sq ft', 'ft': 'ft'}.get(unit, ''):
                continue
            try:
                value = normalize(match['number'], unit)
            except ValueError:
                continue
            first = bisect_right(offsets, match.start()) - 1
            last = bisect_right(offsets, match.end()-1)
            tokens = row[first:last]
            boxes = [t['bbox'] for t in tokens]
            box = [f(b[i] for b in boxes) for i, f in enumerate((min, min, max, max))]
            evidence = dict(page_number=page['page_number'], token_ids=[t['id'] for t in tokens],
                            bbox_normalized=box, location_quality='token_derived')
            ident = sha256(f"{tokens[0]['id']}:{match[0]}".encode()).hexdigest()[:16]
            yield dict(id='obs_'+ident, field=field, value=value, unit=unit,
                       raw_text=match[0], evidence=[evidence], method='native_text',
                       review_status='unreviewed', quality='source_supported', structure_id='main',
                       facet_id=None, area_basis='sloped_surface' if field=='roof_area' else 'unknown',
                       waste_included=False)


def premium(result, text):
    """Return None for unrecognized documents so generic extraction remains intact."""
    if not re.search(r'\beagleview\b', text, re.I) or not re.search(r'premium\s+report', text, re.I):
        return None
    pages = result['pages']
    summaries = [p for p in pages if 'lengths, areas and pitches' in
                 ' '.join(t['text'] for t in p['tokens']).lower()]
    if not summaries:
        return None
    candidates, extras = [], {}
    # Parse summary first for the primary evidence, then cross-check the cover
    # and diagrams. Never use the waste table to infer installed area.
    for page in summaries + [p for p in pages if p not in summaries]:
        for item in _read(page):
            if item['field'] not in _EXTRA:
                candidates.append(item)
                continue
            key = (item['field'], item['value'])
            if key in extras:
                extras[key]['evidence'].extend(item['evidence'])
            else:
                extras[key] = item
    extras = list(extras.values())
    if not candidates:
        return None
    for page in summaries:
        page['classification'] = 'summary'
    result.update(provider='EagleView Premium', support='eagleview_premium_v1',
                  adapter_version='eagleview-premium-1.0', provider_measurements=extras)
    issues = result['issues']
    values = {c['field']: c['value'] for c in candidates}
    missing = {k for k, _ in _LABELS.values()} - _EXTRA - values.keys()
    if missing:
        issues.append(dict(code='incomplete_premium', severity='required',
                           message='Check missing EagleView fields: '+', '.join(sorted(missing))))
    keys = ('ridge_length','hip_length','ridge_hip_length')
    if all(k in values for k in keys):
        ridge, hip, combined = (Decimal(values[k]) for k in keys)
        if ridge + hip != combined:
            for item in candidates:
                if item['field'] in keys:
                    item['quality'] = 'conflicting'
            issues.append(dict(code='ridge_hip_mismatch', severity='required',
                               message='Combined ridge and hip length differs from the component sum. Review rounding and scope.'))
    flashes = sorted({c['value'] for c in extras if c['field']=='flashing_length'})
    note = (' Reported general flashing: ' + ' / '.join(flashes) + ' ft.') if flashes else ''
    issues.append(dict(code='premium_scope', severity='review', message=(
        'Confirm roof scope and mixed pitches before estimating. Predominant pitch does not apply to every facet.'
        + note + ' Verify headwall flashing and pipe counts separately. Missing values are not zero.')))
    return candidates
