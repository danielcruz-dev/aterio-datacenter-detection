"""
Generate a PDF that explains the data-center construction-monitoring codebase.
Writes CODE_EXPLANATION.pdf in the project root.
"""
import os
from fpdf import FPDF

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "CODE_EXPLANATION.pdf")

INK = (30, 30, 34)
MUTED = (110, 110, 120)
ACCENT = (36, 92, 156)
RULE = (210, 210, 216)
CODEBG = (244, 244, 247)


def clean(s):
    """Map the few non-latin-1 glyphs we use to ASCII so core fonts render."""
    return (s.replace("→", "->").replace("–", "-").replace("—", "-")
             .replace("‘", "'").replace("’", "'")
             .replace("“", '"').replace("”", '"')
             .replace("…", "...").replace("±", "+/-")
             .replace("≤", "<=").replace("≥", ">=")
             .replace("²", "2").replace("×", "x").replace("•", "-"))


class PDF(FPDF):
    def header(self):
        if self.page_no() == 1:
            return
        self.set_font("Helvetica", "", 8)
        self.set_text_color(*MUTED)
        self.cell(0, 8, "Data-Center Construction Monitoring - Code Explanation",
                  align="L")
        self.cell(0, 8, f"p. {self.page_no()}", align="R", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*RULE)
        self.line(self.l_margin, 20, self.w - self.r_margin, 20)
        self.ln(6)

    def footer(self):
        self.set_y(-14)
        self.set_font("Helvetica", "", 7.5)
        self.set_text_color(*MUTED)
        self.cell(0, 8, "Aterio energy research - generated 2026-07-02", align="C")


def h1(pdf, text):
    pdf.ln(2)
    pdf.set_font("Helvetica", "B", 15)
    pdf.set_text_color(*ACCENT)
    pdf.multi_cell(0, 7.5, clean(text))
    pdf.set_draw_color(*RULE)
    pdf.line(pdf.l_margin, pdf.get_y() + 0.5, pdf.w - pdf.r_margin, pdf.get_y() + 0.5)
    pdf.ln(3)


def h2(pdf, text):
    pdf.ln(1.5)
    pdf.set_font("Helvetica", "B", 11.5)
    pdf.set_text_color(*INK)
    pdf.multi_cell(0, 6, clean(text))
    pdf.ln(1)


def body(pdf, text):
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(*INK)
    pdf.multi_cell(0, 5.2, clean(text))
    pdf.ln(1.5)


def bullet(pdf, text, indent=6):
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(*INK)
    x = pdf.l_margin + indent
    pdf.set_x(x)
    pdf.cell(4, 5.2, chr(149))
    pdf.set_x(x + 4)
    pdf.multi_cell(0, 5.2, clean(text))
    pdf.ln(0.6)


def code(pdf, text):
    pdf.ln(1)
    pdf.set_font("Courier", "", 8)
    pdf.set_fill_color(*CODEBG)
    pdf.set_text_color(*INK)
    for line in text.split("\n"):
        pdf.cell(0, 4.3, clean("  " + line), fill=True, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)


def kv_table(pdf, rows, c0=52):
    pdf.set_font("Helvetica", "", 9.5)
    w = pdf.w - pdf.l_margin - pdf.r_margin
    for k, v in rows:
        y0 = pdf.get_y()
        pdf.set_font("Courier", "", 9)
        pdf.set_text_color(*ACCENT)
        pdf.multi_cell(c0, 5, clean(k), border=0)
        y1 = pdf.get_y()
        pdf.set_xy(pdf.l_margin + c0, y0)
        pdf.set_font("Helvetica", "", 9.5)
        pdf.set_text_color(*INK)
        pdf.multi_cell(w - c0, 5, clean(v), border=0)
        pdf.set_y(max(y1, pdf.get_y()))
        pdf.set_draw_color(*RULE)
        pdf.line(pdf.l_margin, pdf.get_y() + 0.5, pdf.w - pdf.r_margin, pdf.get_y() + 0.5)
        pdf.ln(1.5)


pdf = PDF(orientation="P", unit="mm", format="A4")
pdf.set_auto_page_break(auto=True, margin=18)
pdf.set_margins(18, 18, 18)
pdf.add_page()

# ---- title block ----
pdf.ln(24)
pdf.set_font("Helvetica", "B", 22)
pdf.set_text_color(*ACCENT)
pdf.multi_cell(0, 10, "Data-Center Construction\nMonitoring Pipeline")
pdf.ln(2)
pdf.set_font("Helvetica", "", 12)
pdf.set_text_color(*INK)
pdf.multi_cell(0, 6, clean("Code explanation & walkthrough"))
pdf.ln(1)
pdf.set_font("Helvetica", "", 10)
pdf.set_text_color(*MUTED)
pdf.multi_cell(0, 5.2, clean(
    "Aterio energy research  -  generated 2026-07-02\n"
    "Scripts: filter_construction_points.py, monitor_construction.py, "
    "export_change_pngs.py, generate_contact_sheet.py, extract_parcels.py"))
pdf.ln(6)
pdf.set_draw_color(*RULE)
pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
pdf.ln(4)
body(pdf,
     "This document explains what each script does, how the construction-"
     "detection algorithm works, the key tunable parameters, and the known "
     "caveats. It reflects the code as run on the 5,032-row data-center "
     "database (Libro1.csv).")

# ---- 1. overview ----
pdf.add_page()
h1(pdf, "1. Overview")
body(pdf,
     "The workspace turns a proprietary data-center database into "
     "satellite-verified construction evidence. Two independent pipelines "
     "share the same source table but do not depend on each other:")
bullet(pdf, "Construction detection - filter the DB to Construction-stage "
            "sites, pull a Sentinel-2 time series for each, detect the onset "
            "of built-up change, score it against the database's construction-"
            "start dates, then export before/after imagery.")
bullet(pdf, "Parcel extraction - for a flagged sample of sites, fetch the "
            "real cadastral parcel polygon from the Regrid API and write an "
            "Esri File Geodatabase.")
pdf.ln(1)
h2(pdf, "End-to-end flow (detection pipeline)")
code(pdf,
     "Libro1.csv  (5,032 building rows)\n"
     "   |  filter_construction_points.py   (stage == Construction, dedupe coords)\n"
     "   v\n"
     "construction_points.csv  (200 unique coordinates)\n"
     "   |  monitor_construction.py         (Sentinel-2 stats -> onset detection)\n"
     "   v\n"
     "construction_detection_results.csv    (200 rows: detected / onset / status)\n"
     "proposed_flag_updates.csv             (120 detections)\n"
     "   |  export_change_pngs.py           (Process API true-color chips)\n"
     "   v\n"
     "change_pngs/*.png  (120 before/after)  +  generate_contact_sheet.py -> index.html")

# ---- 2. data & environment ----
h1(pdf, "2. Data & environment")
h2(pdf, "Inputs")
kv_table(pdf, [
    ("Libro1.csv", "Source database: 5,032 data-center building rows, 81 columns "
                   "(provider, campus, stage, coordinates, power MW, construction "
                   "dates, flags)."),
    (".env", "REGRID_TOKEN (cadastral API); ALLOW_POINT_BUFFER_FALLBACK "
             "(keep false = never fabricate geometry); CDSE_S3_ACCESS_KEY / "
             "CDSE_S3_SECRET_KEY (Copernicus OAuth client credentials)."),
    ("venv", "Python 3.12. Key deps: pandas, numpy, requests, geopandas, shapely, "
             "pyproj, python-dotenv, Pillow (imagery), fpdf2 (this document)."),
])
h2(pdf, "Two satellite APIs, one credential set")
body(pdf,
     "Both imagery steps authenticate against Copernicus Data Space (CDSE) using "
     "the same OAuth client credentials, but hit different endpoints: the "
     "Statistical API (/api/v1/statistics) returns numbers for detection; the "
     "Process API (/api/v1/process) returns rendered PNG pixels for the "
     "before/after chips.")

# ---- 3. filter ----
h1(pdf, "3. filter_construction_points.py")
body(pdf, "Purpose: reduce the full database to the set of points worth analysing.")
bullet(pdf, "Keeps rows where datacenter_stage == 'Construction' (case-insensitive).")
bullet(pdf, "Converts location_latitude / location_longitude to numeric and drops "
            "rows without usable coordinates.")
bullet(pdf, "De-duplicates on the coordinate rounded to 6 dp (~0.1 m) so identical "
            "coordinates are analysed once; building names/ids are aggregated into "
            "one row (coord_key).")
bullet(pdf, "Carries the ground-truth dates (announced / construction_started / "
            "completed / activation) forward for later scoring.")
body(pdf, "Output: construction_points.csv - 200 unique construction coordinates.")

# ---- 4. monitor (the core) ----
pdf.add_page()
h1(pdf, "4. monitor_construction.py  (detection engine)")
body(pdf,
     "This is the core. For every point it builds a Sentinel-2 time series over a "
     "square AOI, removes seasonality, and looks for a sustained step up in "
     "'built-up' signal - the onset of construction - then scores the result "
     "against the database history.")

h2(pdf, "4.1  AOI and spectral indices")
bullet(pdf, "Each point is buffered to a 400 m square (BUFFER_M = 200 m half-side, "
            "~16 ha) in the local UTM zone so pixel resolution is expressed in metres.")
bullet(pdf, "An evalscript computes three per-pixel quantities from Sentinel-2 L2A "
            "bands, keeping only SCL-valid pixels (classes 4/5/6/7 = vegetation, "
            "bare soil, water, unclassified):")
code(pdf,
     "NDBI = (B11 - B08) / (B11 + B08)   built-up index (bare/impervious rises)\n"
     "SWIR =  B11                        raw shortwave brightness\n"
     "NDVI = (B08 - B04) / (B08 + B04)   vegetation (SANITY GUARD ONLY, not a trigger)")
body(pdf,
     "Vegetation is deliberately NOT used as a trigger: it makes the detector robust "
     "to seasonal brown-out and to land that was already bare before construction.")

h2(pdf, "4.2  Time series construction (fetch_series / parse_series)")
bullet(pdf, "The Statistical API aggregates quarterly (AGG_INTERVAL = P3M) at 10 m "
            "over 2021-01 to 2026-06, capping scene cloud at MAX_CLOUD = 60%.")
bullet(pdf, "Quarterly compositing suppresses single-scene noise; a period is dropped "
            "if fewer than MIN_VALID_FRAC = 40% of its pixels are SCL-valid (too cloudy).")

h2(pdf, "4.3  Deseasonalization")
body(pdf,
     "Each index has its calendar-month median climatology subtracted "
     "(deseasonalize): the value for, say, every July has the median-July level "
     "removed. This strips the annual cycle so a genuine step-change is not "
     "confused with normal seasonal variation.")

h2(pdf, "4.4  Onset detection (detect_onset)")
bullet(pdf, "The deseasonalized NDBI and SWIR are each z-scored and summed into one "
            "'built-up' composite score per period.")
bullet(pdf, "The series is scanned for the split point that maximises "
            "median(after) - median(before). A candidate is only accepted if the "
            "elevated level persists into the most recent periods (guards against a "
            "one-off spike), controlled by SUSTAIN / MIN_SIDE.")
bullet(pdf, "Construction is flagged when that rise clears LEVEL_THRESHOLD = 0.8 "
            "z-units; the split date becomes the reported onset_date and the rise "
            "magnitude becomes shift_mag.")
code(pdf,
     "score = z(deseason(NDBI)) + z(deseason(SWIR))\n"
     "for each candidate split i:\n"
     "    diff = median(score[i:]) - median(score[:i])\n"
     "    require median(score[last MIN_SIDE]) - median(before) >= 0.6 * diff\n"
     "keep the split with the largest diff\n"
     "detected = diff >= LEVEL_THRESHOLD (0.8)")

h2(pdf, "4.5  Scoring (score)")
bullet(pdf, "Recall - because every input point is already stage=Construction, a "
            "detection is a true positive; recall = detected / points-with-valid-imagery.")
bullet(pdf, "Temporal agreement - detected onset_date vs the database's "
            "construction_started_date: median absolute error and the share within "
            "+/-3 and +/-6 months.")
body(pdf,
     "Outputs: construction_detection_results.csv (all points) and "
     "proposed_flag_updates.csv (detections, tagged proposed_stage=Construction). "
     "Runs multi-threaded (WORKERS) with a thread-safe auto-refreshing OAuth token.")

# ---- 5. export pngs ----
pdf.add_page()
h1(pdf, "5. export_change_pngs.py  (before/after imagery)")
body(pdf,
     "For each detected site this renders two least-cloud true-color composites over "
     "the SAME 400 m AOI the detector used, and stitches them into one captioned PNG.")
bullet(pdf, "Reuses Token, utm_bbox and BUFFER_M imported from monitor_construction.py "
            "so imagery and analysis share identical geometry and auth.")
bullet(pdf, "'Before' = 2021 H1 least-cloud composite; 'After' = 2026 H1. The "
            "mosaickingOrder=leastCC option picks the clearest pixels in each window.")
bullet(pdf, "True-color evalscript: reflectance x 2.5 gain on B04/B03/B02, clamped to "
            "[0,1]; no-data flattened onto black. Chips are 512 px (oversampled from "
            "Sentinel-2's 10 m native - resolution is the sensor's floor, not a bug).")
bullet(pdf, "Pillow composes header (provider, coord, onset) + two chips + labels. "
            "Runs at low concurrency (workers=3) to avoid CDSE throttling; every "
            "site's status is logged to change_pngs/_manifest.csv.")
body(pdf, "Output: change_pngs/NNN_provider_coord.png (120 files) + manifest.")

# ---- 6. contact sheet ----
h1(pdf, "6. generate_contact_sheet.py")
body(pdf,
     "Reads _manifest.csv and writes change_pngs/index.html - a responsive, "
     "scrollable grid of all 120 before/after pairs that references the PNGs by "
     "relative filename (so it stays small, ~37 KB). Sticky header, per-card caption, "
     "lazy-loaded images, and click-to-open-full-size. Open it in any browser.")

# ---- 7. parcels ----
h1(pdf, "7. extract_parcels.py  (separate cadastral pipeline)")
body(pdf,
     "Independent of detection. For the flag_sample == 'Y' rows it queries the Regrid "
     "point API and picks the parcel that geometrically CONTAINS the coordinate (else "
     "the nearest, flagged as such). It never fabricates geometry - when "
     "ALLOW_POINT_BUFFER_FALLBACK is false, a point with no parcel is recorded in "
     "parcels_not_found.csv. Real polygons are written to datacenter_parcels.gdb "
     "(Esri File Geodatabase) with curated Regrid attributes plus the full field set "
     "as JSON.")
bullet(pdf, "Caveat: the .env Regrid token only returns parcels in Dallas County, TX - "
            "points elsewhere come back empty and land in parcels_not_found.csv.")

# ---- 8. parameters ----
pdf.add_page()
h1(pdf, "8. Key parameters (monitor_construction.py)")
kv_table(pdf, [
    ("BUFFER_M = 200", "Half-side of the square AOI in metres (~16 ha box)."),
    ("WIN_FROM / WIN_TO", "Fixed analysis window 2021-01-01 .. 2026-06-20."),
    ("AGG_INTERVAL = P3M", "Quarterly compositing to suppress single-scene noise."),
    ("MAX_CLOUD = 60", "Scene-level cloud cover cap (%)."),
    ("MIN_VALID_FRAC = 0.40", "Min share of SCL-valid pixels to keep a period."),
    ("BASELINE_PERIODS = 4", "Leading periods treated as the pre-construction baseline."),
    ("MIN_SIDE = 2", "Min periods required before and after a candidate onset."),
    ("SUSTAIN = 2", "Periods the elevated level must persist (sustained rise)."),
    ("LEVEL_THRESHOLD = 0.8", "Built-up rise above baseline (z-units) needed to flag."),
    ("WORKERS = 5", "Parallel detection threads (imagery export uses 3)."),
], c0=48)

# ---- 9. results & caveats ----
h1(pdf, "9. Results & caveats (last full run)")
kv_table(pdf, [
    ("Coverage", "200/200 processed; 158 had valid imagery. The other 42 were mostly "
                 "transient CDSE throttling/connection errors, not true no-data - a "
                 "re-run of just those would recover most."),
    ("Recall", "120/158 = 75.9% of construction sites showed a detectable built-up onset."),
    ("Temporal", "Median onset error 12.1 months; within +/-3 mo 23.1%, +/-6 mo 38.9%."),
], c0=30)
h2(pdf, "Reading the temporal numbers")
body(pdf,
     "The detector fires early far more often than late: many onsets land at the start "
     "of the imagery window (2021 H1) while database construction-start dates are "
     "2024-2025. This is consistent with the sensor catching early site clearing and "
     "grading months-to-years before the database's official construction-start date, "
     "not random error. The window flooring at 2021-01 also pins any site disturbed "
     "before then to the window edge, inflating the apparent error.")
h2(pdf, "Other caveats")
bullet(pdf, "Imagery resolution is Sentinel-2's 10 m floor; chips look blocky at a "
            "400 m box. A higher-res source (e.g. Planet) is the lever if crisper "
            "chips are ever needed.")
bullet(pdf, "PNGs are exported only for detected sites (by design). Non-detections and "
            "failures are not imaged unless requested.")
bullet(pdf, "The Regrid token is Dallas-County-only, limiting the parcel pipeline.")

h1(pdf, "10. How to run")
code(pdf,
     "python filter_construction_points.py        # DB -> construction_points.csv\n"
     "python monitor_construction.py              # detection over all points\n"
     "python monitor_construction.py --limit 8    # quick end-to-end check\n"
     "python export_change_pngs.py --workers 3    # before/after PNGs for detections\n"
     "python generate_contact_sheet.py            # build change_pngs/index.html\n"
     "python extract_parcels.py                   # Regrid parcels -> .gdb (separate)")

pdf.output(OUT)
print(f"Wrote {OUT}")
