# Data-Center Construction Detection

Independently verify — from **Sentinel-2 satellite imagery** — whether data-center
sites listed as *under construction* in Aterio's database are actually being built,
and estimate **when construction started**.

The built-up signal is **NDBI + SWIR brightness** (deseasonalized by calendar-month
climatology). NDVI is used only as a sanity guard, not as a trigger, so the detector
is robust to seasonal vegetation brown-out and to land that was already bare.

## Pipeline

| Step | Script | Input → Output |
|------|--------|----------------|
| 1. Filter to construction sites | `filter_construction_points.py` | `Libro1.csv` → `construction_points.csv` (unique coords) |
| 2. Extract cadastral parcels | `extract_parcels.py` | Regrid API → `datacenter_parcels.gdb`, `parcels_not_found.csv` |
| 3. Detect construction onset | `monitor_construction.py` | Sentinel-2 stats → `construction_detection_results.csv`, `proposed_flag_updates.csv` |
| 4. Export before/after imagery | `export_change_pngs.py` | Sentinel-2 true-color → `change_pngs/`, `change_pngs_onset/` |

### Reporting / QA
- `generate_accuracy_dashboard.py` → `accuracy_dashboard.html`
- `generate_report_pdf.py` → `PROJECT_REPORT.pdf`
- `generate_code_docs_pdf.py` → `CODE_EXPLANATION.pdf`
- `generate_contact_sheet.py` — image contact sheet
- `_cdse_test.py`, `_cdse_test2.py`, `_debug_series.py`, `_sh_smoke.py` — API smoke/debug scripts

## Setup

```bash
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows:
.venv\Scripts\activate

pip install -r requirements.txt

cp .env.example .env   # then fill in your credentials
```

### Credentials (`.env`)
- `REGRID_TOKEN` — [Regrid](https://regrid.com/) parcel API token
- `CDSE_S3_ACCESS_KEY` / `CDSE_S3_SECRET_KEY` — [Copernicus Data Space](https://dataspace.copernicus.eu/) Sentinel Hub OAuth client
- `ALLOW_POINT_BUFFER_FALLBACK` — keep `false` to require real cadastral parcels

## Run

```bash
python filter_construction_points.py
python extract_parcels.py
python monitor_construction.py            # add --limit 8 for a quick check
python export_change_pngs.py --anchor onset
```

## Notes
- **Never commit `.env`** — it holds live API secrets and is gitignored.
- Latest run: 158/200 points processed OK (rest failed on transient CDSE API errors),
  120 detected as active construction.
