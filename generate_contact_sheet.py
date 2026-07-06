"""
Build a scrollable HTML contact sheet of the exported before/after PNGs.
Reads change_pngs/_manifest.csv and writes change_pngs/index.html, which
references the PNGs by relative filename (open it in any browser).
"""
import os
import html
import argparse
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))

ap = argparse.ArgumentParser()
ap.add_argument("--dir", default="change_pngs",
                help="image folder under the project root (e.g. change_pngs_onset)")
args = ap.parse_args()

OUT_DIR = os.path.join(HERE, args.dir)
MANIFEST = os.path.join(OUT_DIR, "_manifest.csv")
INDEX = os.path.join(OUT_DIR, "index.html")
ONSET = "onset" in args.dir

man = pd.read_csv(MANIFEST, dtype=str, keep_default_na=False)
ok = man[man["status"] == "ok"].sort_values(
    "idx", key=lambda s: s.astype(int)).reset_index(drop=True)

cards = []
for _, r in ok.iterrows():
    f = html.escape(r["file"])
    prov = html.escape(r["provider"])
    coord = html.escape(r["coord_key"])
    onset = html.escape(r["onset_date"] or "-")
    cards.append(f"""    <figure>
      <a href="{f}" target="_blank"><img loading="lazy" src="{f}" alt="{prov}"></a>
      <figcaption><b>#{html.escape(r['idx'])} {prov}</b><br>{coord} &middot; onset {onset}</figcaption>
    </figure>""")

doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Detected construction &mdash; {"onset-timed" if ONSET else "before/after"} ({len(ok)} sites)</title>
<style>
  :root {{ color-scheme: dark; }}
  body {{ margin:0; background:#0f0f12; color:#e6e6e6;
         font:14px/1.4 system-ui,Segoe UI,Arial,sans-serif; }}
  header {{ position:sticky; top:0; z-index:1; background:#16161a;
            padding:14px 20px; border-bottom:1px solid #2a2a30; }}
  header h1 {{ margin:0; font-size:17px; }}
  header p {{ margin:4px 0 0; color:#9a9aa2; font-size:13px; }}
  .grid {{ display:grid; gap:16px; padding:20px;
           grid-template-columns:repeat(auto-fill,minmax({560 if ONSET else 460}px,1fr)); }}
  figure {{ margin:0; background:#17171b; border:1px solid #26262c;
            border-radius:8px; overflow:hidden; }}
  figure img {{ width:100%; display:block; }}
  figcaption {{ padding:8px 10px; color:#cfcfd6; font-size:12.5px; }}
  figcaption b {{ color:#f2f2f5; }}
  a {{ color:inherit; text-decoration:none; }}
</style></head><body>
<header>
  <h1>Detected construction &mdash; {"onset-timed (pre &rarr; at onset &rarr; latest)" if ONSET else "before/after"} ({len(ok)} sites)</h1>
  <p>Sentinel-2 true-color, {"panels timed to each site's detected onset" if ONSET else "2021 H1 &rarr; 2026 H1"}, 400&nbsp;m AOI. Click any image to open full size.</p>
</header>
<div class="grid">
{os.linesep.join(cards)}
</div></body></html>"""

with open(INDEX, "w", encoding="utf-8") as fh:
    fh.write(doc)

print(f"Wrote {INDEX} ({len(ok)} cards)")
