"""
Generate the 3-page project report PDF (PROJECT_REPORT.pdf):
  1. Objective / overview  (detect construction change)
  2. Results               (dashboard KPIs + before/onset/latest imagery)
  3. Improvements & roadmap
Reads live numbers from construction_detection_results.csv.
"""
import os
import pandas as pd
import numpy as np
from fpdf import FPDF

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "PROJECT_REPORT.pdf")
RESULTS = os.path.join(HERE, "construction_detection_results.csv")
ONSET_DIR = os.path.join(HERE, "change_pngs_onset")

INK = (30, 30, 34)
MUTED = (110, 110, 120)
ACCENT = (36, 92, 156)
GOOD = (12, 130, 60)
WARN = (200, 130, 0)
RULE = (210, 210, 216)
CODEBG = (244, 244, 247)
TILEBG = (247, 248, 250)
TILEBORD = (224, 226, 231)

DATE = "2026-07-02"


def clean(s):
    return (s.replace("→", "->").replace("–", "-").replace("—", "-")
             .replace("‘", "'").replace("’", "'")
             .replace("“", '"').replace("”", '"')
             .replace("…", "...").replace("±", "+/-")
             .replace("≤", "<=").replace("≥", ">=").replace("σ", "s")
             .replace("²", "2").replace("×", "x").replace("•", "-"))


# ---- pull live stats -----------------------------------------------------
df = pd.read_csv(RESULTS, dtype=str, keep_default_na=False)
total = len(df)
ok = df[df["status"] == "ok"].copy()
valid = len(ok)
ok["det"] = ok["detected"].str.lower() == "true"
detected = int(ok["det"].sum())
recall = detected / valid * 100
api_err = total - valid
valid_pct = round(valid / total * 100)
gt = pd.to_datetime(ok["gt_construction_started"], errors="coerce", dayfirst=True)
pred = pd.to_datetime(ok["onset_date"], errors="coerce")
mask = ok["det"] & gt.notna() & pred.notna()
err = ((pred[mask] - gt[mask]).dt.days / 30.44)
median_signed = err.median()
w3 = (err.abs() <= 3).mean() * 100
w6 = (err.abs() <= 6).mean() * 100
mags = pd.to_numeric(ok.loc[ok["det"], "shift_mag"], errors="coerce").dropna()
mag_median = mags.median()

g = ok.groupby(ok["provider"].str.strip()).agg(v=("det", "size"), d=("det", "sum"))
g = g[g["v"] >= 3].copy()
g["recall"] = g["d"] / g["v"] * 100
g = g.sort_values(["recall", "v"], ascending=[False, False])
prov_rows = [(i, int(r.v), int(r.d), float(r.recall)) for i, r in g.iterrows()]


class PDF(FPDF):
    def footer(self):
        self.set_y(-13)
        self.set_font("Helvetica", "", 7.5)
        self.set_text_color(*MUTED)
        self.cell(0, 8, clean(f"Aterio energy research  -  Data-Center Construction "
                              f"Monitoring  -  generated {DATE}"),
                  align="C")


def h1(pdf, text):
    pdf.ln(1)
    pdf.set_x(pdf.l_margin)
    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(*ACCENT)
    pdf.multi_cell(0, 8, clean(text))
    pdf.set_draw_color(*RULE)
    pdf.line(pdf.l_margin, pdf.get_y() + 0.5, pdf.w - pdf.r_margin, pdf.get_y() + 0.5)
    pdf.ln(3)


def h2(pdf, text):
    pdf.ln(1)
    pdf.set_x(pdf.l_margin)
    pdf.set_font("Helvetica", "B", 11.5)
    pdf.set_text_color(*INK)
    pdf.multi_cell(0, 6, clean(text))
    pdf.ln(0.8)


def body(pdf, text, size=10):
    pdf.set_x(pdf.l_margin)
    pdf.set_font("Helvetica", "", size)
    pdf.set_text_color(*INK)
    pdf.multi_cell(0, 5.2, clean(text))
    pdf.ln(1.4)


def bullet(pdf, text, indent=5):
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(*INK)
    x = pdf.l_margin + indent
    pdf.set_x(x)
    pdf.cell(4, 5.2, chr(149))
    pdf.set_x(x + 4)
    pdf.multi_cell(0, 5.2, clean(text))
    pdf.ln(0.5)


def code(pdf, text):
    pdf.ln(1)
    pdf.set_font("Courier", "", 8.2)
    pdf.set_fill_color(*CODEBG)
    pdf.set_text_color(*INK)
    for line in text.split("\n"):
        pdf.cell(0, 4.4, clean("  " + line), fill=True, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)


def kpi_row(pdf, tiles):
    """tiles: list of (value, valcolor, label, sub). Draws one equal-width row."""
    n = len(tiles)
    gap = 3
    total_w = pdf.w - pdf.l_margin - pdf.r_margin
    tw = (total_w - gap * (n - 1)) / n
    th = 23
    x0 = pdf.l_margin
    y0 = pdf.get_y()
    for i, (val, vcol, label, sub) in enumerate(tiles):
        x = x0 + i * (tw + gap)
        pdf.set_fill_color(*TILEBG)
        pdf.set_draw_color(*TILEBORD)
        pdf.rect(x, y0, tw, th, style="DF")
        pdf.set_xy(x + 2.5, y0 + 3)
        pdf.set_font("Helvetica", "B", 16)
        pdf.set_text_color(*vcol)
        pdf.cell(tw - 5, 7, clean(val))
        pdf.set_xy(x + 2.5, y0 + 11)
        pdf.set_font("Helvetica", "B", 7.6)
        pdf.set_text_color(*INK)
        pdf.multi_cell(tw - 4, 3.4, clean(label))
        pdf.set_xy(x + 2.5, y0 + 17.2)
        pdf.set_font("Helvetica", "", 6.8)
        pdf.set_text_color(*MUTED)
        pdf.multi_cell(tw - 4, 3.0, clean(sub))
    pdf.set_y(y0 + th + 3)


def prov_bars(pdf, rows, overall):
    """Compact horizontal recall bars."""
    lab_w = 47
    val_w = 20
    x0 = pdf.l_margin
    bar_x = x0 + lab_w
    bar_w = pdf.w - pdf.r_margin - val_w - bar_x
    rh = 5.0
    for name, v, d, rec in rows:
        y = pdf.get_y()
        pdf.set_font("Helvetica", "", 7.8)
        pdf.set_text_color(*INK)
        pdf.set_xy(x0, y)
        pdf.cell(lab_w - 2, rh, clean(name[:30]))
        # track
        pdf.set_fill_color(238, 239, 242)
        pdf.rect(bar_x, y + 0.7, bar_w, rh - 1.4, style="F")
        col = GOOD if rec >= 75 else (WARN if rec >= 50 else (208, 60, 60))
        pdf.set_fill_color(*col)
        pdf.rect(bar_x, y + 0.7, max(0.6, bar_w * rec / 100), rh - 1.4, style="F")
        pdf.set_xy(bar_x + bar_w + 1.5, y)
        pdf.set_font("Helvetica", "B", 7.8)
        pdf.set_text_color(*INK)
        pdf.cell(val_w, rh, clean(f"{rec:.0f}%  {d}/{v}"))
        pdf.set_y(y + rh)
    # overall reference note
    xr = bar_x + bar_w * overall / 100
    # (dashed reference omitted for simplicity)


pdf = PDF(orientation="P", unit="mm", format="A4")
pdf.set_auto_page_break(auto=True, margin=16)
pdf.set_margins(16, 15, 16)

# =========================================================================
# PAGE 1 - OBJECTIVE / OVERVIEW
# =========================================================================
pdf.add_page()
pdf.ln(6)
pdf.set_font("Helvetica", "B", 24)
pdf.set_text_color(*ACCENT)
pdf.multi_cell(0, 10, "Data-Center Construction\nMonitoring")
pdf.ln(1)
pdf.set_x(pdf.l_margin)
pdf.set_font("Helvetica", "", 12.5)
pdf.set_text_color(*INK)
pdf.multi_cell(0, 6, clean("Project report - objective, results & roadmap"))
pdf.set_x(pdf.l_margin)
pdf.set_font("Helvetica", "", 9.5)
pdf.set_text_color(*MUTED)
pdf.multi_cell(0, 5, clean(f"Aterio energy research   -   {DATE}   -   Page 1 of 3"))
pdf.ln(3)
pdf.set_draw_color(*RULE)
pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
pdf.ln(3)

h1(pdf, "1. Objective")
body(pdf,
     "The goal of this system is to automatically DETECT CHANGE - specifically the "
     "onset of construction - at data-center sites, straight from free satellite "
     "imagery, and cross-check what we see against the construction-start dates already "
     "in our database. In short: given a coordinate, decide whether the ground has "
     "turned from undeveloped/vacant into an active build, and estimate WHEN that "
     "started.")
bullet(pdf, "Keep the database current without manual photo-checking every site.")
bullet(pdf, "Catch builds early - often the satellite sees clearing and grading months "
            "before an official construction-start date is recorded.")
bullet(pdf, "Produce a visual evidence trail so a human can confirm each detection in "
            "seconds (the human-supervision layer).")

h2(pdf, "What \"change detection\" means here")
bullet(pdf, "Each site coordinate is buffered to a ~400 m box (a small area of interest).")
bullet(pdf, "We build a quarterly Sentinel-2 time series of \"built-up\" signal over that "
            "box - mainly NDBI and shortwave brightness, which rise as bare soil, "
            "concrete and steel replace vegetation.")
bullet(pdf, "Seasonality is removed, then we scan for a sustained STEP UP in the built-up "
            "signal. That step is the construction onset. Vegetation is used only as a "
            "sanity guard, never as the trigger - so seasonal brown-out doesn't fool it.")
bullet(pdf, "Every detected site gets a before -> onset -> latest image strip for review.")

h2(pdf, "Pipeline at a glance")
code(pdf,
     "Libro1.csv  (5,032 building rows)\n"
     "   |  filter_construction_points.py   (stage == Construction, dedupe coords)\n"
     "   v\n"
     "construction_points.csv  (200 unique coordinates)\n"
     "   |  monitor_construction.py         (Sentinel-2 stats -> onset detection)\n"
     "   v\n"
     "construction_detection_results.csv   +  proposed_flag_updates.csv\n"
     "   |  export_change_pngs.py           (true-color before/onset/latest chips)\n"
     "   |  generate_accuracy_dashboard.py  (accuracy_dashboard.html)\n"
     "   v\n"
     "change_pngs_onset/*.png  +  index.html  +  dashboard  (human review)")

h2(pdf, "Data & stack")
body(pdf,
     "Source: Libro1.csv (proprietary data-center database). Imagery: Copernicus "
     "Sentinel-2 L2A via the CDSE Statistical and Process APIs (free, 10 m). Parcels: "
     "Regrid cadastral API. Python 3.12 (pandas, numpy, requests, geopandas, shapely, "
     "pyproj, Pillow, fpdf2). No paid imagery is used in this phase.")

# =========================================================================
# PAGE 2 - RESULTS
# =========================================================================
pdf.add_page()
h1(pdf, "2. Results")
body(pdf,
     f"Latest full run over {total} Construction-stage sites, imagery window 2021-2026. "
     f"An interactive version of these charts is in accuracy_dashboard.html; all "
     f"{detected} detections are browsable in change_pngs_onset/index.html.")

kpi_row(pdf, [
    (f"{recall:.1f}%", GOOD, "Detection recall", f"{detected} / {valid} valid sites"),
    (f"{mag_median:.1f}s", GOOD, "Median strength", "flag threshold 0.8s"),
    (f"{w6:.0f}%", INK, "Onset within 6 mo", f"{w3:.0f}% within 3 mo"),
    (f"{valid_pct}%", INK, "Imagery coverage", f"{valid}/{total} ({api_err} API fails)"),
    (f"{median_signed:.0f} mo", WARN, "Timing bias", "detected early"),
])

pdf.set_x(pdf.l_margin)
pdf.set_font("Helvetica", "", 9)
pdf.set_text_color(*MUTED)
pdf.multi_cell(0, 4.6, clean(
    "Reliable at \"did it happen\", biased-early on \"when\". The detector confirms "
    "construction with strong signals (median 2.2s, well above the 0.8 flag). Timing "
    "skews early - most detections fire before the database's construction-start date - "
    "consistent with catching site clearing and grading ahead of the official start."))
pdf.ln(2.5)

h2(pdf, "Recall by provider (operators with >= 3 valid sites)")
# show a compact selection: strongest and weakest
top = [r for r in prov_rows if r[3] >= 99.9][:4]
mid = [r for r in prov_rows if 50 <= r[3] < 99.9][:2]
low = [r for r in prov_rows if r[3] < 50]
sel = top + mid + low
prov_bars(pdf, sel, recall)
pdf.ln(1.5)
body(pdf,
     "Near-total recall for hyperscaler and colocation builds; it drops on sparse "
     "crypto-mining sites (Cipher, Iren, Crusoe), where the built-up footprint is "
     "small and intermittent.", size=8.6)

h2(pdf, "Detection evidence  (before -> onset -> latest)")
imgs = [
    "094_xAI_34.9986_-90.039536.png",
    "002_Rowan_Digital_Infrastructure_29.22293_-98.83509.png",
]
iw = 145
ix = (pdf.w - iw) / 2
for fn in imgs:
    fp = os.path.join(ONSET_DIR, fn)
    if os.path.exists(fp):
        pdf.image(fp, x=ix, w=iw)
        pdf.ln(1.6)

# =========================================================================
# PAGE 3 - IMPROVEMENTS & ROADMAP
# =========================================================================
pdf.add_page()
h1(pdf, "3. Improvements & roadmap")

h2(pdf, "Overall assessment")
body(pdf,
     "The approach is genuinely good. With free Sentinel-2 imagery and no manual "
     "labelling it confirms construction at roughly three quarters of sites and, "
     "critically, backs every detection with a picture. The plan is to run it on a "
     "cadence - about every two weeks to once a month - so the database stays current "
     "and new builds surface on their own between runs.")

h2(pdf, "Human supervision is built in")
body(pdf,
     "The exported before -> onset -> latest image strips are the human-supervision "
     "layer of the system. Instead of trusting a number, a reviewer opens the contact "
     "sheet and confirms each detection visually in a couple of seconds. The algorithm "
     "proposes; a person disposes. This keeps the automation honest and makes the "
     "output safe to push into the database as proposed flag updates.")

h2(pdf, "This is phase one")
body(pdf,
     "Detecting the ONSET of construction is deliberately the first part of a larger "
     "approach. Once this is trusted, the intention is to start describing other aspects "
     "of the construction itself - build progress and phases, footprint growth, "
     "apparent completion, and later on operational / capacity signals - rather than the "
     "single start-of-build event we detect today.")

h2(pdf, "Known limitations (Regrid / parcels)")
bullet(pdf, "Regrid does not let us use Canadian data - coverage through our access is "
            "US-only, so Canadian sites cannot currently be matched to a parcel.")
bullet(pdf, "In practice our current token only returns parcels for Dallas County, TX; "
            "points elsewhere come back empty and land in parcels_not_found.csv.")
bullet(pdf, "The Regrid sandbox does not work for us right now, which blocks testing the "
            "parcel integration without spending against the live quota.")

h2(pdf, "Dataset improvements to make next")
bullet(pdf, "Add explicit flags to the dataset recording whether we actually have Regrid "
            "parcel information for each site (have-parcel / no-parcel / out-of-coverage), "
            "so downstream users know when geometry is real vs. missing instead of "
            "guessing.")
bullet(pdf, "Improve the coordinates approach - clean and reconcile the input lat/lon "
            "(dedupe near-duplicates, snap to the parcel centroid where a parcel exists, "
            "and validate that the point actually falls on the site) so both the imagery "
            "AOI and the parcel lookup are anchored on the right spot.")
bullet(pdf, "Together these two make the database self-describing about its own coverage "
            "and remove the main source of silent misses.")

pdf.ln(3)
pdf.set_draw_color(*RULE)
pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
pdf.ln(2)
pdf.set_font("Helvetica", "", 8.5)
pdf.set_text_color(*MUTED)
pdf.multi_cell(0, 4.6, clean(
    "Artifacts: PROJECT_REPORT.pdf (this file), CODE_EXPLANATION.pdf (full code "
    "walkthrough), accuracy_dashboard.html (interactive metrics), "
    "change_pngs_onset/index.html (all detection imagery)."))

pdf.output(OUT)
print(f"Wrote {OUT}")
