# EagleView Premium measurements

Upload a native-text Premium PDF to a project. For an older upload, run extraction again. The review screen should identify EagleView Premium. Check the highlighted sources and verify the selected structure. The adapter reads the summary, cover and diagrams without AI or network calls. It retains repeated evidence, flags disagreements and treats the reported surface area as pre-waste. Scope and mixed pitches still need human review.

## Regression samples

Use the original downloads. Lengths below are feet and surface area is square feet.

| Sample | Area | Predominant pitch | Ridges | Hips | Combined | Valleys | Rakes | Eaves | Step flashing |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [Small](https://www.eagleview.com/wp-content/uploads/2019/04/Sample-Premium-Roof-Report-Small.pdf) | 3,978 | 4/12 | 64 | 229 | 293 | 90 | 4 | 324 | 39 |
| [Medium](https://www.eagleview.com/wp-content/uploads/2019/04/Sample-Premium-Roof-Report-Med.pdf) | 3,915 | 6/12 | 70 | 349 | 419 | 184 | 35 | 439 | 102 |
| [Large](https://www.eagleview.com/wp-content/uploads/2017/06/Sample-Premium-Roof-Report-Lg.pdf) | 6,788 | 10/12 | 120 | 315 | 435 | 288 | 114 | 276 | 16 |

The extraction response also retains facet count, drip edge, and general flashing under `data.provider_measurements` with source tokens. These are reference quantities. General flashing does not establish headwall length. These samples do not establish pipe counts either. The estimate remains partial until those inputs are reviewed separately. Never enter a zero solely because a value is absent.

## Reproduce the checks

Download all three files to a private folder outside the repository, retaining their original filenames. With the project Python environment active, run from the repository root in PowerShell.

```powershell
$env:EAGLEVIEW_DIR = "$HOME\Downloads"
python -m pytest tests/test_eagleview.py -q
```

The three optional tests upload the actual PDFs through FastAPI, run the worker and PDF renderer, and check the observations, evidence and missing-cost inputs using the SQLite test database. Test uploads and page images remain in the ignored local runtime. Without the environment variable the offline layout and fallback tests still run. Do not commit provider PDFs or page images.

This baseline covers only the linked editions. Scans, other products, combined jobs, different layouts and language variants need independent checks.
