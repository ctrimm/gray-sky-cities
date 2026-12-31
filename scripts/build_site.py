#!/usr/bin/env python3
"""Generate the GitHub Pages site in docs/ from the bundled CSVs.

Index page plus one static subroute per city at docs/city/<slug>/index.html
(clean shareable URLs on GitHub Pages, no JS routing). Interactive pages:
Recharts stacked-bar charts and a pre-rendered SVG US map (state outlines
projected at build time from scripts/data/states-10m.json, us-atlas /
Census TIGER), embedded JSON data, vendored JS shared from docs/vendor/
(prop-types, React, ReactDOM, Recharts UMD builds; no CDN), chart PNGs
copied into docs/ as downloads. Re-run after regenerating data or charts.
"""
import csv
import json
import re
import math
import pathlib
import shutil

REPO = pathlib.Path(__file__).resolve().parent.parent
DATA = REPO / "src/gray_sky_mcp/data"
DOCS = REPO / "docs"


def read_csv(name):
    with open(DATA / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


fb = read_csv("gray-sky-five-bucket.csv")
ccd = read_csv("gray-sky-rankings.csv")
assert len(fb) == len(ccd) == 190

fb_sorted = sorted(fb, key=lambda r: float(r["total_gray"]))
fb_overall = {(r["city"], r["state"]): i + 1 for i, r in enumerate(fb_sorted)}
ccd_sorted = sorted(ccd, key=lambda r: float(r["overcast_cloudy_days"]))
ccd_overall = {(r["city"], r["state"]): i + 1 for i, r in enumerate(ccd_sorted)}
ccd_by_key = {(r["city"], r["state"]): r for r in ccd}

def slugify(city, state):
    base = re.sub(r"[^a-z0-9]+", "-", city.lower()).strip("-")
    st = "dc" if state == "D.C." else state.lower()
    return f"{base}-{st}"


rows = []
for r in fb_sorted:
    key = (r["city"], r["state"])
    c = ccd_by_key[key]
    rows.append({
        "city": r["city"], "state": r["state"], "tier": r["tier"],
        "slug": slugify(r["city"], r["state"]),
        "pop": int(r["pop"]), "lat": float(r["lat"]), "lon": float(r["lon"]),
        "station": r["station"],
        "fb": {
            "overall": fb_overall[key],
            "tier_rank": int(r["rank_least_total_gray"]),
            "snow": float(r["snow"]), "rain": float(r["rain"]),
            "dry": float(r["dry_overcast"]), "partly": float(r["partly"]),
            "blue": float(r["blue"]), "total": float(r["total_gray"]),
            "coverage": float(r["coverage"]),
        },
        "ccd": {
            "overall": ccd_overall[key],
            "tier_rank": int(c["rank_least_gray"]),
            "blue": float(c["blue_clear_days"]),
            "partly": float(c["partly_cloudy_days"]),
            "overcast": float(c["overcast_cloudy_days"]),
            "rain": float(c["rain_days_no_measurable_snow_1991_2020"]),
            "snow": float(c["snow_days_1991_2020"]),
            "years": int(c["cloud_record_years"]),
        },
    })

# ---------------------------------------------------------------- US map ---
# Albers conic projection, d3 geoAlbersUsa arrangement: CONUS plus Alaska
# (0.35 scale) and Hawaii insets along the bottom. State outlines are
# decoded from the vendored us-atlas topojson and projected here so the
# page needs no geo libraries at runtime.

def albers(lon0, lat0, phi1, phi2):
    p1, p2, p0 = map(math.radians, (phi1, phi2, lat0))
    n = 0.5 * (math.sin(p1) + math.sin(p2))
    theta = lambda lon: n * math.radians(lon - lon0)
    c = math.cos(p1) ** 2 + 2 * n * math.sin(p1)
    rho = lambda lat: math.sqrt(max(c - 2 * n * math.sin(math.radians(lat)), 0)) / n
    rho0 = rho(lat0)

    def project(lon, lat):
        t, r = theta(lon), rho(lat)
        return (r * math.sin(t), rho0 - r * math.cos(t))
    return project


PROJ = {
    "conus": albers(-96, 37.5, 29.5, 45.5),
    "ak": albers(-154, 58.5, 55, 65),
    "hi": albers(-157, 19.9, 8, 18),
}
REGION = {"02": "ak", "15": "hi"}  # FIPS: Alaska, Hawaii; 72 Puerto Rico skipped
MAP_W, MAP_H = 960, 600


def decode_topojson(path):
    topo = json.loads(path.read_text(encoding="utf-8"))
    sx, sy = topo["transform"]["scale"]
    tx, ty = topo["transform"]["translate"]
    arcs = []
    for arc in topo["arcs"]:
        x = y = 0
        pts = []
        for dx, dy in arc:
            x += dx
            y += dy
            pts.append((x * sx + tx, y * sy + ty))
        arcs.append(pts)

    def ring(arc_ids):
        pts = []
        for i in arc_ids:
            seg = arcs[i] if i >= 0 else list(reversed(arcs[~i]))
            pts.extend(seg[1:] if pts else seg)
        return pts

    states = []
    for geom in topo["objects"]["states"]["geometries"]:
        if geom["id"] in ("60", "66", "69", "72", "78"):  # territories
            continue
        polys = geom["arcs"] if geom["type"] == "MultiPolygon" else [geom["arcs"]]
        states.append({
            "id": geom["id"], "name": geom["properties"]["name"],
            "region": REGION.get(geom["id"], "conus"),
            "polys": [[ring(r) for r in poly] for poly in polys],
        })
    return states


def fit_transform(points, box):
    """Scale/translate projected points into box (x, y, w, h), y flipped."""
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    scale = min(box[2] / (maxx - minx), box[3] / (maxy - miny))
    ox = box[0] + (box[2] - (maxx - minx) * scale) / 2 - minx * scale
    oy = box[1] + (box[3] - (maxy - miny) * scale) / 2 + maxy * scale
    return lambda p: (p[0] * scale + ox, oy - p[1] * scale)


def build_map_svg():
    states = decode_topojson(REPO / "scripts/data/states-10m.json")
    projected = {}
    for region in PROJ:
        pts = []
        for s in states:
            if s["region"] != region:
                continue
            s["proj"] = [[[PROJ[region](lon, lat) for lon, lat in ring]
                          for ring in poly] for poly in s["polys"]]
            pts += [p for poly in s["proj"] for ring in poly for p in ring]
        projected[region] = pts
    # CONUS fills the frame; AK/HI insets overlay the empty bottom-left.
    # AK raw extent is wide (Aleutians); fit by width so it stays compact.
    boxes = {"conus": (4, 0, MAP_W - 8, 508),
             "ak": (2, MAP_H - 172, 238, 168),
             "hi": (246, MAP_H - 112, 152, 108)}
    tf = {r: fit_transform(projected[r], boxes[r]) for r in PROJ}

    def path_d(polys):
        out = []
        for poly in polys:
            for ring in poly:
                pts, last = [], None
                for p in ring:
                    q = tf_cur(p)
                    if last is None or abs(q[0] - last[0]) + abs(q[1] - last[1]) > 0.8:
                        pts.append(q)
                        last = q
                if len(pts) > 2:
                    out.append("M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + "Z")
        return "".join(out)

    parts = [f'<svg id="usmap" viewBox="0 0 {MAP_W} {MAP_H}" role="img" '
             'aria-label="Map of the United States with 190 cities colored by total gray days">']
    for s in states:
        tf_cur = tf[s["region"]]
        parts.append(f'<path class="state" d="{path_d(s["proj"])}">'
                     f'<title>{s["name"]}</title></path>')
    radius = {"small": 3.4, "mid": 4.4, "large": 5.6}
    hits, dots = [], []
    for r in rows:  # least gray first so grayest dots draw on top
        region = {"AK": "ak", "HI": "hi"}.get(r["state"], "conus")
        x, y = tf[region](PROJ[region](r["lon"], r["lat"]))
        f = r["fb"]
        info = (f'{r["city"]}, {r["state"]} ({r["tier"]}) - {f["total"]:.0f} total gray days '
                f'(snow {f["snow"]:.0f}, rain {f["rain"]:.0f}, dry overcast {f["dry"]:.0f}, '
                f'partly {f["partly"]:.0f}, blue {f["blue"]:.0f})')
        # Invisible larger hit circles go under all dots (see below) so a
        # neighbor's hit area never steals an exact click on a dot.
        hits.append(
            f'<circle class="hit" cx="{x:.1f}" cy="{y:.1f}" r="18" '
            f'data-city="{r["city"]}, {r["state"]}" data-slug="{r["slug"]}" '
            f'data-info="{info}"></circle>')
        dots.append(
            f'<circle class="dot" cx="{x:.1f}" cy="{y:.1f}" r="{radius[r["tier"]]}" '
            f'fill="{gray_color(f["total"])}" data-city="{r["city"]}, {r["state"]}" '
            f'data-slug="{r["slug"]}" data-info="{info}" tabindex="0" role="link" '
            f'aria-label="{r["city"]}, {r["state"]}: {f["total"]:.0f} total gray days. Open city page.">'
            f'<title>{r["city"]}, {r["state"]}: {f["total"]:.0f} total gray days</title></circle>')
    parts.extend(hits)
    parts.extend(dots)
    parts.append("</svg>")
    return "".join(parts)


COLOR_STOPS = [(48, (47, 127, 196)), (120, (127, 179, 217)),
               (185, (201, 205, 210)), (240, (122, 128, 138)),
               (292, (58, 63, 71))]


def gray_color(total):
    for (v0, c0), (v1, c1) in zip(COLOR_STOPS, COLOR_STOPS[1:]):
        if total <= v1:
            t = (total - v0) / (v1 - v0)
            rgb = tuple(round(a + (b - a) * t) for a, b in zip(c0, c1))
            return "#%02x%02x%02x" % rgb
    return "#%02x%02x%02x" % COLOR_STOPS[-1][1]


MAP_SVG = build_map_svg()
GRADIENT = ",".join(f"{gray_color(v)} {round((v - 48) / 244 * 100)}%"
                    for v, _ in COLOR_STOPS)

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns=%27http://www.w3.org/2000/svg%27 viewBox=%270 0 16 16%27%3E%3Crect width=%2716%27 height=%2716%27 rx=%273%27 fill=%27%235b6670%27/%3E%3Crect width=%278%27 height=%2716%27 rx=%273%27 fill=%27%232f7fc4%27/%3E%3C/svg%3E">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Gray-sky cities: U.S. cities ranked least to most gray</title>
<meta name="description" content="190 U.S. cities ranked by gray-sky days: snow, rain, dry overcast, partly cloudy, and blue-sky days summing to 365, from NOAA station records 1991-2020.">
<style>
:root{--ink:#1a2733;--muted:#5b6670;--blue:#2f7fc4;--line:#d8e2ea;--bg:#f7fafc;--card:#fff}
*{box-sizing:border-box}
body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:var(--ink);background:var(--bg);line-height:1.55}
main{max-width:1120px;margin:0 auto;padding:24px 18px 64px}
h1{font-size:2rem;line-height:1.15;margin:8px 0 10px}
h2{font-size:1.35rem;margin:36px 0 10px}
p{margin:8px 0}
.lede{font-size:1.08rem;color:#33424f}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin:16px 0}
.caveats{border-left:4px solid #c47f2f}
.callout{border-left:4px solid var(--blue)}
img.chart{width:100%;height:auto;display:block;background:#fff;border:1px solid var(--line);border-radius:10px;margin:12px 0}
.chartbox{background:#fff;border:1px solid var(--line);border-radius:10px;padding:10px 6px}
.chartscroll{overflow-y:auto;max-height:78vh;border:1px solid var(--line);border-radius:10px;background:#fff}
.legend{display:flex;flex-wrap:wrap;gap:14px;font-size:.9rem;margin:8px 2px}
.legend span{display:inline-flex;align-items:center;gap:6px}
.sw{width:14px;height:14px;border-radius:3px;display:inline-block}
.mapwrap{position:relative;background:#fff;border:1px solid var(--line);border-radius:10px;padding:8px}
#usmap{width:100%;height:auto;display:block}
#usmap .state{fill:#eef3f7;stroke:#b9c9d6;stroke-width:.7}
#usmap .dot{stroke:#fff;stroke-width:.8;opacity:.9;cursor:pointer}
#usmap .hit{fill:transparent;cursor:pointer}
#usmap .dot:focus{outline:none;stroke:#1a2733;stroke-width:2;opacity:1}
#usmap .dot:hover,#usmap .dot:focus{stroke:#1a2733;stroke-width:1.6;opacity:1}
#maptip{position:absolute;pointer-events:none;background:#1a2733;color:#fff;border-radius:8px;padding:8px 10px;font-size:.85rem;line-height:1.4;max-width:280px;display:none;z-index:5}
.gradbar{height:12px;border-radius:6px;margin:10px 2px 4px}
.gradlabels{display:flex;justify-content:space-between;font-size:.82rem;color:var(--muted)}
.controls{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:14px 0}
.controls input[type=search]{padding:10px 12px;border:1px solid var(--line);border-radius:8px;font-size:1rem;min-width:210px;flex:1 1 210px}
.seg{display:inline-flex;border:1px solid var(--line);border-radius:8px;overflow:hidden}
.seg button{border:0;background:#fff;padding:10px 14px;font-size:.95rem;cursor:pointer;color:var(--ink);min-height:44px}
.seg button[aria-pressed=true]{background:var(--blue);color:#fff}
.tablewrap{overflow:auto;max-height:75vh;background:#fff;border:1px solid var(--line);border-radius:10px;-webkit-overflow-scrolling:touch}
table{border-collapse:collapse;width:100%;font-size:.92rem;white-space:nowrap}
th,td{padding:7px 10px;text-align:right;border-bottom:1px solid #edf2f6}
thead th{position:sticky;top:0;z-index:3;background:#eef4f9;cursor:pointer;user-select:none;box-shadow:0 1px 0 var(--line)}
thead th:focus-visible{outline:2px solid var(--blue);outline-offset:-2px}
.backlink{display:inline-block;margin:4px 0 2px;font-weight:600}
.prevnext{display:flex;justify-content:space-between;gap:14px;flex-wrap:wrap;margin:26px 0 6px}
.prevnext a{font-weight:600}
th:first-child,td:first-child,th:nth-child(2),td:nth-child(2){text-align:left}
td:nth-child(2),th:nth-child(2){position:sticky;left:0;background:#fff;z-index:2}
thead th:nth-child(2){background:#eef4f9;z-index:4}
tbody tr:hover td{background:#f2f8fc}
.badge{display:inline-block;padding:1px 7px;border-radius:999px;background:#e3eef7;color:#205a86;font-size:.8rem}
.gray{font-weight:700}
.muted{color:var(--muted);font-size:.92rem}
a{color:#205a86}
footer{margin-top:44px;color:var(--muted);font-size:.92rem}
.addcmp{border:1px solid var(--line);background:#fff;border-radius:999px;width:32px;height:32px;line-height:1;cursor:pointer;font-size:1rem;color:#205a86;vertical-align:middle;margin-left:6px}
.addcmp:hover{background:#e3eef7}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0}
.chip{display:inline-flex;align-items:center;gap:8px;background:#e3eef7;color:#174a6e;border-radius:999px;padding:6px 8px 6px 14px;font-weight:600}
.chip button{border:0;background:#fff;border-radius:999px;width:32px;height:32px;cursor:pointer;font-size:1rem;line-height:1;color:#174a6e}
.cmpsearch{position:relative;flex:1 1 240px}
.cmpsearch input{width:100%;padding:10px 12px;border:1px solid var(--line);border-radius:8px;font-size:1rem}
.cmpresults{position:absolute;left:0;right:0;top:calc(100% + 4px);background:#fff;border:1px solid var(--line);border-radius:10px;box-shadow:0 10px 30px rgba(26,39,51,.16);z-index:10;overflow:hidden;display:none}
.cmpresults button{display:flex;justify-content:space-between;width:100%;border:0;background:#fff;padding:11px 14px;font-size:.98rem;cursor:pointer;text-align:left;color:var(--ink)}
.cmpresults button:hover{background:#f2f8fc}
.cmptablewrap{overflow-x:auto;-webkit-overflow-scrolling:touch}
.cmptable th,.cmptable td{text-align:right}
.cmptable th:first-child,.cmptable td:first-child{text-align:left;position:sticky;left:0;background:#fff;z-index:2}
.cmptable thead th:first-child{background:#eef4f9}
td.best{background:#e6f4ea;font-weight:700}
td.worst{background:#fdecec;font-weight:700}
.citylink{cursor:pointer;color:#205a86;font-weight:600;text-decoration:none}
.citylink:hover{text-decoration:underline}
#detail{display:none}
#detail.open{display:block}
.detailhead{display:flex;flex-wrap:wrap;gap:10px;align-items:baseline;justify-content:space-between}
.detailhead h2{margin:0}
.closebtn{border:1px solid var(--line);background:#fff;border-radius:8px;padding:8px 14px;cursor:pointer;font-size:.95rem;min-height:40px}
.statgrid{display:flex;flex-wrap:wrap;gap:8px 22px;margin:10px 0;font-size:.95rem}
.statgrid b{display:block;font-size:1.15rem}
.heatwrap{overflow-x:auto;-webkit-overflow-scrolling:touch}
.heat{display:grid;grid-template-columns:44px repeat(12,minmax(30px,1fr));gap:2px;min-width:520px;font-size:.78rem}
.heat .hc{height:18px;border-radius:3px}
.heat .hl{display:flex;align-items:center;color:var(--muted)}
.heat .hm{text-align:center;color:var(--muted)}
.replayctl{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:12px 0}
.replayctl input[type=range]{flex:1 1 180px;min-height:36px}
.playbtn{border:0;background:var(--blue);color:#fff;border-radius:8px;padding:10px 18px;font-size:1rem;cursor:pointer;min-height:44px;min-width:96px}
.yearread{font-size:1.5rem;font-weight:700;min-width:74px}
.tip{background:#fff;border:1px solid var(--line);border-radius:10px;padding:10px 12px;box-shadow:0 8px 24px rgba(26,39,51,.14);font-size:.9rem}
.tip b{display:block;margin-bottom:4px}
.tip .row{display:flex;justify-content:space-between;gap:18px}
@media (min-width:641px){
  #tbl{table-layout:fixed}
  #tbl th:nth-child(1){width:6%}#tbl th:nth-child(2){width:19%}
  #tbl th:nth-child(3){width:7%}#tbl th:nth-child(4){width:11%}
  #tbl th:nth-child(5){width:6%}#tbl th:nth-child(6){width:6%}
  #tbl th:nth-child(7){width:10%}#tbl th:nth-child(8){width:7%}
  #tbl th:nth-child(9){width:6%}#tbl th:nth-child(10){width:7%}
  #tbl th:nth-child(11){width:8%}#tbl th:nth-child(12){width:7%}
  #tbl td{overflow:hidden;text-overflow:ellipsis}
  #tbl td:nth-child(2){overflow:visible}
}
@media (max-width:640px){
  main{padding:14px 10px 48px}
  h1{font-size:1.55rem}
  h2{font-size:1.18rem;margin:28px 0 8px}
  .card{padding:12px 12px}
  .lede{font-size:1rem}
  table{font-size:.86rem}
  th,td{padding:7px 7px}
  [data-key="pop"],[data-key="coverage"],[data-key="tier_rank"],[data-key="years"],
  [data-key="tier"],[data-key="partly"],[data-key="dry"]{display:none}
  #tbl th{white-space:normal;font-size:.78rem;line-height:1.25}
  #tbl th,#tbl td{padding:7px 4px}
  #tbl td:nth-child(2){white-space:normal;min-width:112px;line-height:1.3}
  #tbl{font-size:.84rem}
  .addcmp{width:34px;height:34px;margin-left:4px}
  .controls input[type=search]{min-width:0}
  .seg{flex:1 1 auto}
  .seg button{flex:1;padding:10px 6px}
  .chartscroll{max-height:70vh}
}
</style>
</head>
<body>
<main>
<h1>Gray-sky cities</h1>
<p><a href="future/"><strong>New: Forecast Atlas</strong> - TimesFM extrapolation of
these records to 2032 and 2052, with uncertainty intervals (statistical
extrapolation, not a climate model).</a></p>
<p class="lede">190 U.S. cities ranked from least to most gray, where every day of the year
lands in exactly one of five buckets: <strong>snow, rain, dry overcast, partly cloudy,
or blue/clear</strong>. The buckets sum to 365. Total gray is snow + rain + dry overcast.</p>
<p>Rainy and snowy days are usually cloudy too, so the five categories only sum to 365
under a priority rule applied to daily records, 1991-2020: a day with measurable snow
counts as snow; otherwise a day with measurable rain counts as rain; otherwise the day
is classified by its average daylight sky cover (overcast, partly cloudy, or blue).
Cities are grouped by city-proper population: small 25,000-99,999 (63 cities),
mid-size 100,000-499,999 (91), large 500,000+ (36). Yuma, Arizona is the least gray
city overall at 48 gray days a year; Hilo, Hawaii is the grayest at 292, almost all rain.</p>

<div class="card caveats">
<strong>Read this before quoting a number.</strong>
<ul>
<li>The universe is cities with a NOAA Comparative Climatic Data station record, not
literally every U.S. city. There is no official sky-cover day count for every place.</li>
<li>Stations are mostly airports, which can differ from downtown near coasts, lakes,
and mountains.</li>
<li>Sky cover in 1991-2020 comes mostly from ASOS ceilometers, which see clouds below
about 12,000 feet; the older NOAA table came from human observers seeing the whole sky.
That inflates blue days in the interior West (Tucson: 275 blue here vs 193 clear in the
NOAA table). Total gray is more stable across methods than the blue/partly split, and
one-or-two-day rank gaps are noise.</li>
<li>The 365-day sum is by construction of the priority rule, not an official NOAA count.</li>
</ul>
</div>

<h2>Where the gray is</h2>
<p>Each dot is a city, colored by total gray days and sized by tier
(small, mid-size, large). Hover or tap a dot for its five buckets.</p>
<div class="mapwrap">
__MAP_SVG__
<div id="maptip" role="status"></div>
<div class="gradbar" style="background:linear-gradient(90deg,__GRADIENT__)"></div>
<div class="gradlabels"><span>48 gray days (Yuma, AZ)</span><span>total gray days per year</span><span>292 (Hilo, HI)</span></div>
</div>

<h2>All 190 cities, least to most total gray</h2>
<div class="legend" aria-hidden="true">
<span><i class="sw" style="background:#2f7fc4"></i>Blue/clear</span>
<span><i class="sw" style="background:#b9d6ea"></i>Partly cloudy</span>
<span><i class="sw" style="background:#5b6670"></i>Dry overcast</span>
<span><i class="sw" style="background:#2e8b6e"></i>Rain</span>
<span><i class="sw" style="background:#d9e6f2"></i>Snow</span>
</div>
<div class="chartscroll"><div id="chart-overall"><p class="muted" style="padding:12px">Loading chart...</p></div></div>
<p class="muted">Scroll inside the chart to see all 190 cities. Hover or tap a bar for the full breakdown.</p>

<h2>Least and most gray within each size tier</h2>
<div class="controls">
<span class="seg" id="chartTierSeg" role="group" aria-label="Chart size tier">
<button data-tier="small" aria-pressed="false">Small</button><button data-tier="mid" aria-pressed="true">Mid-size</button><button data-tier="large" aria-pressed="false">Large</button>
</span>
<span class="muted">Eight least gray and eight most gray in the tier.</span>
</div>
<div class="chartbox"><div id="chart-tier"><p class="muted" style="padding:12px">Loading chart...</p></div></div>

<h2>Compare cities</h2>
<p>Pick up to four cities to see them side by side. Click any city name, map dot, or chart bar to open that city's page with seasonal detail. The selection is in the URL,
so a comparison link can be shared. You can also add a city from the table below
with its + button.</p>
<div class="controls">
<div class="cmpsearch">
<input type="search" id="cmpq" placeholder="Add a city to compare" aria-label="Add a city to compare" autocomplete="off">
<div class="cmpresults" id="cmpresults"></div>
</div>
<span class="muted" id="cmpmsg"></span>
</div>
<div class="chips" id="cmpchips"></div>
<div class="chartbox"><div id="chart-compare"></div></div>
<div class="cmptablewrap" style="margin-top:12px"><table class="cmptable" id="cmptable"></table></div>

<h2>Explore the data</h2>
<p>Two datasets: the <strong>five-bucket</strong> classification above (sums to 365), and
the <strong>NOAA CCD ledger</strong>, where blue + partly + overcast sum to about 365 and
rain/snow are an overlapping overlay. Click a column header to sort.</p>
<div class="controls">
<input type="search" id="q" placeholder="Search city or state" aria-label="Search city or state">
<span class="seg" id="tierSeg" role="group" aria-label="Size tier filter">
<button data-tier="all" aria-pressed="true">All tiers</button><button data-tier="small" aria-pressed="false">Small</button><button data-tier="mid" aria-pressed="false">Mid</button><button data-tier="large" aria-pressed="false">Large</button>
</span>
<span class="seg" id="dsSeg" role="group" aria-label="Dataset">
<button data-ds="fb" aria-pressed="true">Five-bucket</button><button data-ds="ccd" aria-pressed="false">NOAA CCD ledger</button>
</span>
<span class="muted" id="count"></span>
</div>
<div class="tablewrap"><table id="tbl"><thead></thead><tbody></tbody></table></div>
<p class="muted" id="tblnote"></p>

<div class="card callout">
<h2 style="margin-top:0">Is Pittsburgh the cloudiest city?</h2>
<p>By overcast days, no: Pittsburgh averages 203 cloudy days in the NOAA table, behind
Juneau (280), Seattle (226), Portland (222), Buffalo (208), and others. Its reputation
comes from sunshine: about 42% of possible sunshine and roughly 2,021 sunshine hours a
year, the fewest of any major U.S. metro in the NOAA-based rankings that circulate, with
only 59 clear days. In the five-bucket accounting Pittsburgh has 36 blue days and 240
total gray days, fourth-grayest among mid-size cities behind Syracuse, Anchorage, and
Rochester. Seattle and Portland pile up more fully overcast days; Pittsburgh's partly
cloudy days are darker and its winters are especially sunless.</p>
</div>

<h2>Sources and method</h2>
<ul>
<li>Sky ledger and station universe: <a href="https://www.ncei.noaa.gov/products/land-based-station/comparative-climatic-data">NOAA/NCEI Comparative Climatic Data</a> (clear 0-3/10, partly 4-7/10, cloudy 8-10/10 average daylight sky cover; station period of record through 2023).</li>
<li>Hourly sky observations 1991-2020: NOAA Integrated Surface Database, <a href="https://www.ncei.noaa.gov/data/global-hourly/doc/isd-lite-format-document.pdf">ISD-lite format documentation</a> (ISD-lite 1991-2012, full ISD cloud layers 2013-2020).</li>
<li>Daily rain and snow: <a href="https://www.ncei.noaa.gov/data/daily-summaries/doc/GHCND_documentation.pdf">NOAA GHCN-Daily documentation</a> (rain at least 0.01 in with no measurable snow; snow at least 0.1 in).</li>
<li>Population tiers: <a href="https://www.census.gov/data/tables/time-series/demo/popest/2020s-total-cities-and-towns.html">Census Vintage 2025 incorporated-place estimates</a>, July 1, 2025 (Hilo and Kahului use 2020 Census CDP populations).</li>
<li>Map outlines: <a href="https://github.com/topojson/us-atlas">us-atlas</a> state boundaries derived from U.S. Census Bureau TIGER cartographic boundary files, Albers projection with Alaska and Hawaii insets.</li>
</ul>
<p>Full methodology, exactness limits, data files, build scripts, and a local MCP server
for querying the rankings live in the
<a href="https://github.com/ctrimm/gray-sky-cities">gray-sky-cities repository</a>.</p>

<h2>Downloadable charts</h2>
<p class="muted">Static versions of the charts above, for slides and print.</p>
<p><a href="gray-sky-all-cities.png" download>Download the all-cities chart (PNG)</a></p>
<a href="gray-sky-all-cities.png"><img class="chart" src="gray-sky-all-cities.png" alt="Stacked bars for all 190 cities sorted least to most total gray days, split into blue, partly cloudy, dry overcast, rain, and snow days"></a>
<p><a href="gray-sky-five-bucket.png" download>Download the by-tier chart (PNG)</a></p>
<a href="gray-sky-five-bucket.png"><img class="chart" src="gray-sky-five-bucket.png" alt="Stacked bars showing the eight least gray and eight most gray cities in each size tier"></a>

<footer>Built from NOAA and Census public data. Rankings are reproducible under the stated
choices, not official NOAA counts.</footer>
</main>
<script src="vendor/prop-types.min.js"></script>
<script src="vendor/react.production.min.js"></script>
<script src="vendor/react-dom.production.min.js"></script>
<script src="vendor/Recharts.js"></script>
<script>
const DATA = __DATA_JSON__;
const BUCKETS = [
  ["blue","Blue/clear","#2f7fc4"],["partly","Partly cloudy","#b9d6ea"],
  ["dry","Dry overcast","#5b6670"],["rain","Rain","#2e8b6e"],
  ["snow","Snow","#d9e6f2"]];
const byKey = {};
DATA.forEach(r => byKey[r.city + ", " + r.state] = r);
function chartRow(r){
  return {label: r.city + ", " + r.state, city: r.city, state: r.state,
    tier: r.tier, slug: r.slug, blue: r.fb.blue, partly: r.fb.partly, dry: r.fb.dry,
    rain: r.fb.rain, snow: r.fb.snow, total: r.fb.total,
    overall: r.fb.overall, tierRank: r.fb.tier_rank};
}

/* ---------------- Recharts ---------------- */
(function(){
  if(!window.React || !window.Recharts){
    document.querySelectorAll("#chart-overall,#chart-tier,#chart-compare")
      .forEach(el => el.innerHTML = '<p class="muted" style="padding:12px">Chart library failed to load; the table and downloadable charts below have the same data.</p>');
    return;
  }
  const e = React.createElement;
  const R = window.Recharts;
  function Tip(props){
    if(!props.active || !props.payload || !props.payload.length) return null;
    const d = props.payload[0].payload;
    const rows = BUCKETS.map(b =>
      e("div", {className:"row", key:b[0]},
        e("span", null, b[1]), e("span", null, Math.round(d[b[0]]) + " days")));
    rows.push(e("div", {className:"row", key:"total"},
      e("span", null, e("b", null, "Total gray")),
      e("span", null, e("b", null, Math.round(d.total) + " days"))));
    return e("div", {className:"tip"},
      e("b", null, d.city + ", " + d.state + " (" + d.tier + ", #" + d.overall + " of 190)"),
      rows);
  }
  function stacked(data, height, labelWidth){
    return e(R.ResponsiveContainer, {width:"100%", height:height},
      e(R.BarChart, {data:data, layout:"vertical",
          margin:{top:6, right:18, bottom:6, left:6}, barCategoryGap:"18%"},
        e(R.XAxis, {type:"number", domain:[0,365],
          tick:{fontSize:11}, ticks:[0,60,120,180,240,300,365],
          label:{value:"days per year", position:"insideBottomRight", offset:-2, fontSize:11}}),
        e(R.YAxis, {type:"category", dataKey:"label", width:labelWidth,
          interval:0, tick:{fontSize:11}}),
        e(R.CartesianGrid, {horizontal:false, stroke:"#e3ecf3"}),
        e(R.Tooltip, {content:e(Tip), cursor:{fill:"rgba(47,127,196,.08)"}}),
        BUCKETS.map(b => e(R.Bar, {key:b[0], dataKey:b[0], name:b[1],
          stackId:"days", fill:b[2], isAnimationActive:false,
          cursor:"pointer",
          onClick: (d) => { location.href = "city/" + d.slug + "/"; }}))));
  }
  const narrow = window.innerWidth < 640;
  ReactDOM.createRoot(document.getElementById("chart-overall"))
    .render(stacked(DATA.map(chartRow), 190 * 24 + 40, narrow ? 118 : 168));
  const tierRoot = ReactDOM.createRoot(document.getElementById("chart-tier"));
  window.renderTierChart = function(tier){
    const inTier = DATA.filter(r => r.tier === tier);
    const show = inTier.slice(0, 8).concat(inTier.slice(-8));
    tierRoot.render(stacked(show.map(chartRow), 16 * 32 + 50, narrow ? 118 : 168));
  };
  window.renderTierChart("mid");
  const cmpRoot = ReactDOM.createRoot(document.getElementById("chart-compare"));
  window.renderCompareChart = function(cities){
    if(!cities.length){
      cmpRoot.render(e("p", {className:"muted", style:{padding:"12px"}},
        "Add a city above to compare."));
      return;
    }
    cmpRoot.render(stacked(cities.map(chartRow),
      Math.max(170, cities.length * 68 + 50), narrow ? 118 : 168));
  };
})();
document.querySelectorAll("#chartTierSeg button").forEach(b =>
  b.addEventListener("click", () => {
    document.querySelectorAll("#chartTierSeg button").forEach(x =>
      x.setAttribute("aria-pressed", x === b ? "true" : "false"));
    if(window.renderTierChart) window.renderTierChart(b.dataset.tier);
  }));

/* ---------------- Map tooltip ---------------- */
(function(){
  const tip = document.getElementById("maptip");
  const wrap = document.querySelector(".mapwrap");
  function show(dot){
    tip.textContent = dot.dataset.info;
    tip.style.display = "block";
    const wr = wrap.getBoundingClientRect(), dr = dot.getBoundingClientRect();
    let x = dr.left - wr.left + 14, y = dr.top - wr.top - 10;
    x = Math.min(x, wr.width - 290);
    tip.style.left = Math.max(4, x) + "px";
    tip.style.top = Math.max(4, y) + "px";
  }
  document.querySelectorAll("#usmap .dot, #usmap .hit").forEach(dot => {
    dot.addEventListener("mouseenter", () => show(dot));
    dot.addEventListener("click", () => {
      location.href = "city/" + dot.dataset.slug + "/"; });
    dot.addEventListener("mouseleave", () => tip.style.display = "none");
    dot.addEventListener("focus", () => show(dot));
    dot.addEventListener("blur", () => tip.style.display = "none");
    dot.addEventListener("keydown", ev => {
      if(ev.key === "Enter" || ev.key === " "){
        ev.preventDefault();
        location.href = "city/" + dot.dataset.slug + "/";
      }
    });
  });
})();

/* ---------------- Compare ---------------- */
const compare = {cities: []};
const cmpChips = document.getElementById("cmpchips");
const cmpTable = document.getElementById("cmptable");
const cmpMsg = document.getElementById("cmpmsg");
function cmpKey(r){ return r.city + ", " + r.state; }
function setCompare(cities, push){
  compare.cities = cities.slice(0, 4);
  cmpChips.innerHTML = compare.cities.map(r =>
    '<span class="chip"><a class="citylink" href="city/' + r.slug + '/">' + cmpKey(r) + "</a>" +
    '<button aria-label="Remove ' + cmpKey(r) + '" data-remove="' + cmpKey(r) +
    '">&times;</button></span>').join("");
  cmpChips.querySelectorAll("button").forEach(b =>
    b.addEventListener("click", () =>
      setCompare(compare.cities.filter(r => cmpKey(r) !== b.dataset.remove), true)));
  if(window.renderCompareChart) window.renderCompareChart(compare.cities);
  renderCompareTable();
  if(push){
    const u = new URL(location.href);
    if(compare.cities.length)
      u.searchParams.set("compare", compare.cities.map(r =>
        r.city + "," + r.state).join(";"));
    else u.searchParams.delete("compare");
    history.replaceState(null, "", u.pathname + u.search);
  }
}
function renderCompareTable(){
  const cs = compare.cities;
  if(!cs.length){ cmpTable.innerHTML = ""; return; }
  const totals = cs.map(r => r.fb.total);
  const least = Math.min.apply(null, totals), most = Math.max.apply(null, totals);
  const rowsDef = [
    ["Tier", r => r.tier, null],
    ["Population", r => r.pop.toLocaleString("en-US"), null],
    ["Blue/clear", r => Math.round(r.fb.blue), "blue"],
    ["Partly cloudy", r => Math.round(r.fb.partly), null],
    ["Dry overcast", r => Math.round(r.fb.dry), null],
    ["Rain", r => Math.round(r.fb.rain), null],
    ["Snow", r => Math.round(r.fb.snow), null],
    ["Total gray", r => Math.round(r.fb.total), "total"],
    ["Overall rank (least gray = 1)", r => "#" + r.fb.overall + " of 190", null],
    ["Tier rank", r => "#" + r.fb.tier_rank, null],
    ["NOAA CCD overcast days", r => Math.round(r.ccd.overcast), null]
  ];
  let html = "<thead><tr><th>Measure</th>" +
    cs.map(r => "<th>" + cmpKey(r) + "</th>").join("") + "</tr></thead><tbody>";
  rowsDef.forEach(def => {
    html += "<tr><td>" + def[0] + "</td>" + cs.map(r => {
      let cls = "";
      if(def[2] === "total" && cs.length > 1){
        if(r.fb.total === least) cls = ' class="best"';
        if(r.fb.total === most) cls = ' class="worst"';
      }
      return "<td" + cls + ">" + def[1](r) + "</td>";
    }).join("") + "</tr>";
  });
  cmpTable.innerHTML = html + "</tbody>";
}
function addCompare(r){
  if(compare.cities.some(c => cmpKey(c) === cmpKey(r))){
    cmpMsg.textContent = cmpKey(r) + " is already in the comparison.";
    return;
  }
  if(compare.cities.length >= 4){
    cmpMsg.textContent = "Four cities max; remove one first.";
    return;
  }
  cmpMsg.textContent = "";
  setCompare(compare.cities.concat([r]), true);
}
window.addCompareByKey = function(key){
  const r = byKey[key];
  if(r){ addCompare(r); document.getElementById("cmpchips")
    .scrollIntoView({behavior:"smooth", block:"center"}); }
};
(function(){
  const input = document.getElementById("cmpq");
  const box = document.getElementById("cmpresults");
  input.addEventListener("input", () => {
    const q = input.value.trim().toLowerCase();
    if(q.length < 2){ box.style.display = "none"; return; }
    const hits = DATA.filter(r =>
      (r.city + " " + r.state).toLowerCase().includes(q)).slice(0, 8);
    box.innerHTML = hits.map(r =>
      '<button data-key="' + cmpKey(r) + '"><span>' + cmpKey(r) +
      ' <span class="badge">' + r.tier + '</span></span><span class="muted">' +
      Math.round(r.fb.total) + " gray</span></button>").join("");
    box.style.display = hits.length ? "block" : "none";
    box.querySelectorAll("button").forEach(b =>
      b.addEventListener("click", () => {
        addCompare(byKey[b.dataset.key]);
        input.value = ""; box.style.display = "none";
      }));
  });
  document.addEventListener("click", ev => {
    if(!box.contains(ev.target) && ev.target !== input)
      box.style.display = "none";
  });
  const param = new URLSearchParams(location.search).get("compare");
  let initial = [];
  if(param){
    initial = param.split(";").map(s => {
      const i = s.lastIndexOf(",");
      return i < 0 ? null
        : byKey[s.slice(0, i).trim() + ", " + s.slice(i + 1).trim()];
    }).filter(Boolean);
  }
  if(!initial.length)
    initial = ["Pittsburgh, PA", "Seattle, WA", "Phoenix, AZ"]
      .map(k => byKey[k]).filter(Boolean);
  setCompare(initial, false);
})();

/* Old ?city=City,ST links redirect to the city's subroute. */
(function(){
  const param = new URLSearchParams(location.search).get("city");
  if(param){
    const i = param.lastIndexOf(",");
    const key = i < 0 ? param
      : param.slice(0, i).trim() + ", " + param.slice(i + 1).trim();
    if(byKey[key]) location.replace("city/" + byKey[key].slug + "/");
  }
  document.addEventListener("keydown", ev => {
    if(ev.key === "Escape"){
      const box = document.getElementById("cmpresults");
      if(box) box.style.display = "none";
      if(document.activeElement) document.activeElement.blur();
    }
  });
})();

/* ---------------- Data table ---------------- */
const COLS = {
 fb: [
  ["overall","Rank"],["city","City"],["tier","Tier"],["pop","Population"],
  ["snow","Snow"],["rain","Rain"],["dry","Dry overcast"],["partly","Partly"],
  ["blue","Blue"],["total","Gray"],["tier_rank","Tier rank"],["coverage","Coverage"]],
 ccd: [
  ["overall","Rank"],["city","City"],["tier","Tier"],["pop","Population"],
  ["blue","Blue/clear"],["partly","Partly"],["overcast","Overcast"],
  ["rain","Rain (overlay)"],["snow","Snow (overlay)"],["tier_rank","Tier rank"],
  ["years","Cloud record (yrs)"]]
};
const NOTES = {
 fb: "Five-bucket priority classification, 1991-2020, scaled to 365 days. Coverage is the share of days classified; median 98%, minimum 81% (Denver).",
 ccd: "NOAA CCD sky means over each station's period of record (blue + partly + overcast = 364-366 after rounding); rain/snow are a 1991-2020 GHCN overlay and double-count sky days if added."
};
let state = {tier:"all", ds:"fb", q:"", sortKey:"overall", sortDir:1};
const thead = document.querySelector("#tbl thead");
const tbody = document.querySelector("#tbl tbody");
function val(row, key){
  if(key==="city") return row.city + ", " + row.state;
  if(key==="tier") return row.tier;
  if(key==="pop") return row.pop;
  return row[state.ds][key];
}
function fmt(row, key){
  const v = val(row, key);
  if(key==="city") return '<a class="citylink" href="city/' + row.slug + '/">' + v + "</a>" +
    '<button class="addcmp" title="Add to comparison" aria-label="Add ' + v +
    ' to comparison" data-add="' + v + '">+</button>';
  if(key==="tier") return '<span class="badge">' + v + "</span>";
  if(key==="pop") return v.toLocaleString("en-US");
  if(key==="coverage") return Math.round(v*100) + "%";
  if(key==="total" || key==="overcast") return '<span class="gray">' + Math.round(v) + "</span>";
  return Math.round(v);
}
function render(){
  const cols = COLS[state.ds];
  thead.innerHTML = "<tr>" + cols.map(c =>
    '<th data-key="' + c[0] + '" tabindex="0" scope="col"' +
    (state.sortKey===c[0]
      ? ' aria-sort="' + (state.sortDir>0 ? "ascending" : "descending") + '"' : "") +
    ">" + c[1] +
    (state.sortKey===c[0] ? (state.sortDir>0 ? " &#9650;" : " &#9660;") : "") +
    "</th>").join("") + "</tr>";
  thead.querySelectorAll("th").forEach(th => {
    const sort = () => {
      const k = th.dataset.key;
      if(state.sortKey===k) state.sortDir *= -1; else {state.sortKey=k; state.sortDir=1;}
      render();
    };
    th.addEventListener("click", sort);
    th.addEventListener("keydown", ev => {
      if(ev.key === "Enter" || ev.key === " "){ ev.preventDefault(); sort(); }
    });
  });
  let rows = DATA.filter(r =>
    (state.tier==="all" || r.tier===state.tier) &&
    (r.city + " " + r.state).toLowerCase().includes(state.q));
  rows.sort((a,b) => {
    const va = val(a, state.sortKey), vb = val(b, state.sortKey);
    return (typeof va === "string" ? va.localeCompare(vb) : va - vb) * state.sortDir;
  });
  tbody.innerHTML = rows.map(r =>
    "<tr>" + cols.map(c =>
      '<td data-key="' + c[0] + '">' + fmt(r, c[0]) + "</td>").join("") +
    "</tr>").join("");
  tbody.querySelectorAll(".addcmp").forEach(b =>
    b.addEventListener("click", () => window.addCompareByKey(b.dataset.add)));
  document.getElementById("count").textContent = rows.length + " of 190 cities";
  document.getElementById("tblnote").textContent = NOTES[state.ds];
}
document.getElementById("q").addEventListener("input", e => {
  state.q = e.target.value.trim().toLowerCase(); render();
});
function seg(id, attr, apply){
  document.querySelectorAll("#" + id + " button").forEach(b =>
    b.addEventListener("click", () => {
      document.querySelectorAll("#" + id + " button").forEach(x =>
        x.setAttribute("aria-pressed", x===b ? "true" : "false"));
      apply(b.dataset[attr]); render();
    }));
}
seg("tierSeg", "tier", v => state.tier = v);
seg("dsSeg", "ds", v => { state.ds = v; state.sortKey = "overall"; state.sortDir = 1; });
render();
</script>
</body>
</html>
"""


DETAIL_JS = r'''/* ---------------- City detail ---------------- */
const MONTHS = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
const MONTH_DAYS = [31,28,31,30,31,30,31,31,30,31,30,31];
let detailRoot = null;
(function(){
  if(!window.React || !window.Recharts) return;
  const e = React.createElement;
  const R = window.Recharts;
  const STOPS = [[0.13,[47,127,196]],[0.33,[127,179,217]],[0.51,[201,205,210]],
                 [0.66,[122,128,138]],[0.82,[58,63,71]]];
  function shareColor(share){
    for(let i = 0; i < STOPS.length - 1; i++){
      const a = STOPS[i], b = STOPS[i + 1];
      if(share <= b[0] || i === STOPS.length - 2){
        const t = Math.max(0, Math.min(1, (share - a[0]) / (b[0] - a[0])));
        const rgb = a[1].map((v, j) => Math.round(v + (b[1][j] - v) * t));
        return "rgb(" + rgb.join(",") + ")";
      }
    }
  }
  function MonthTip(props){
    if(!props.active || !props.payload || !props.payload.length) return null;
    const d = props.payload[0].payload;
    return e("div", {className:"tip"}, e("b", null, d.month),
      BUCKETS.map(b => e("div", {className:"row", key:b[0]},
        e("span", null, b[1]), e("span", null, d[b[0]].toFixed(1) + " days"))),
      e("div", {className:"row"}, e("span", null, e("b", null, "Gray share")),
        e("span", null, e("b", null, Math.round(d.grayShare) + "%"))));
  }
  function Detail(props){
    const r = props.city, d = props.data;
    const [yearIdx, setYearIdx] = React.useState(29);
    const [playing, setPlaying] = React.useState(false);
    const [speed, setSpeed] = React.useState(1);
    React.useEffect(() => { setYearIdx(29); setPlaying(false); }, [r.city, r.state]);
    React.useEffect(() => {
      if(!playing) return;
      const id = setInterval(() =>
        setYearIdx(i => (i + 1) % 30), 900 / speed);
      return () => clearInterval(id);
    }, [playing, speed]);
    if(!d) return e("p", {className:"muted"}, "No seasonal data for this city.");
    const monthData = d.m.map((m, i) => ({
      month: MONTHS[i], snow: m[0], rain: m[1], dry: m[2], partly: m[3],
      blue: m[4], grayShare: (m[0] + m[1] + m[2]) / MONTH_DAYS[i] * 100}));
    const yearData = d.y.map((y, i) => ({
      year: 1991 + i, snow: y[0], rain: y[1], dry: y[2], partly: y[3],
      blue: y[4], total: y[5]}));
    const cur = yearData[yearIdx];
    const avg = {label: "1991-2020 avg", snow: r.fb.snow, rain: r.fb.rain,
      dry: r.fb.dry, partly: r.fb.partly, blue: r.fb.blue, total: r.fb.total};
    const replayData = [{...cur, label: String(cur.year)}, avg];
    const narrow = window.innerWidth < 640;
    const stat = (label, value) =>
      e("span", {key: label}, e("b", null, value), label);
    return e("div", null,
      e("div", {className:"statgrid"},
        stat("tier", r.tier),
        stat("population", r.pop.toLocaleString("en-US")),
        stat("total gray days/yr", Math.round(r.fb.total)),
        stat("blue days/yr", Math.round(r.fb.blue)),
        stat("overall rank (least gray = 1)", "#" + r.fb.overall + " of 190"),
        stat("tier rank", "#" + r.fb.tier_rank),
        stat("station", r.station),
        stat("days classified", Math.round(r.fb.coverage * 100) + "%")),
      e("h3", null, "Seasonal pattern: average days per month"),
      e(R.ResponsiveContainer, {width:"100%", height: narrow ? 300 : 340},
        e(R.ComposedChart, {data: monthData, margin:{top:8, right:8, bottom:4, left:-14}},
          e(R.CartesianGrid, {vertical:false, stroke:"#e3ecf3"}),
          e(R.XAxis, {dataKey:"month", tick:{fontSize:11}, interval:0}),
          e(R.YAxis, {tick:{fontSize:11}}),
          e(R.YAxis, {yAxisId:"share", orientation:"right", domain:[0,100],
            tick:{fontSize:11}, tickFormatter: v => v + "%"}),
          e(R.Tooltip, {content: e(MonthTip)}),
          BUCKETS.map(b => e(R.Bar, {key:b[0], dataKey:b[0], name:b[1],
            stackId:"days", fill:b[2], isAnimationActive:false})),
          e(R.Line, {yAxisId:"share", dataKey:"grayShare", name:"Gray share",
            stroke:"#1a2733", strokeWidth:2, dot:{r:3}, isAnimationActive:false}))),
      e("p", {className:"muted"},
        "Stacked bars are average days in each month; the dark line is the share of the month that is gray (snow + rain + dry overcast)."),
      e("h3", null, "Heatmap: gray days by month and year"),
      e("div", {className:"heatwrap"}, e("div", {className:"heat"},
        e("span", {className:"hl", key:"corner"}, ""),
        MONTHS.map(m => e("span", {className:"hm", key:m}, m)),
        d.h.map((rowH, yi) => [
          e("span", {className:"hl", key:"y" + yi}, String(1991 + yi))
        ].concat(rowH.map((g, mi) =>
          e("span", {className:"hc", key: yi + "-" + mi,
            title: MONTHS[mi] + " " + (1991 + yi) + ": " +
              (g < 0 ? "insufficient data" : g.toFixed(1) + " gray days of " + MONTH_DAYS[mi]),
            style:{background: g < 0 ? "#e8edf1" : shareColor(g / MONTH_DAYS[mi])}})))))),
      e("p", {className:"muted"},
        "Darker is grayer. Hover a cell for the exact count; pale gray cells had too few classified days."),
      e("h3", null, "Year-by-year replay"),
      e("div", {className:"replayctl"},
        e("button", {className:"playbtn",
          onClick: () => setPlaying(p => !p)}, playing ? "Pause" : "Play"),
        e("span", {className:"yearread"}, String(cur.year)),
        e("input", {type:"range", min:0, max:29, value:yearIdx,
          "aria-label":"Replay year",
          onChange: ev => { setPlaying(false); setYearIdx(Number(ev.target.value)); }}),
        e("span", {className:"seg", role:"group", "aria-label":"Replay speed"},
          [0.5, 1, 2, 4].map(sp =>
            e("button", {key:sp, "aria-pressed": speed === sp ? "true" : "false",
              onClick: () => setSpeed(sp)}, sp + "x")))),
      e("p", null, cur.year + ": ", e("b", null, Math.round(cur.total) + " total gray days"),
        d.yc && d.yc[yearIdx] < 0.8
          ? " (only " + Math.round(d.yc[yearIdx] * 100) +
            "% of days classified this year; scaled up, treat with care)"
          : "",
        " vs " + Math.round(avg.total) + " in the 1991-2020 average (" +
        (cur.total >= avg.total ? "+" : "") + Math.round(cur.total - avg.total) + ")."),
      e(R.ResponsiveContainer, {width:"100%", height:170},
        e(R.BarChart, {data: replayData, layout:"vertical",
            margin:{top:4, right:18, bottom:4, left:6}},
          e(R.XAxis, {type:"number", domain:[0,365],
            ticks:[0,60,120,180,240,300,365], tick:{fontSize:11}}),
          e(R.YAxis, {type:"category", dataKey:"label", width:96,
            interval:0, tick:{fontSize:11}}),
          BUCKETS.map(b => e(R.Bar, {key:b[0], dataKey:b[0], name:b[1],
            stackId:"days", fill:b[2], isAnimationActive:false})))),
      e(R.ResponsiveContainer, {width:"100%", height:190},
        e(R.LineChart, {data: yearData, margin:{top:8, right:18, bottom:4, left:-14}},
          e(R.CartesianGrid, {vertical:false, stroke:"#e3ecf3"}),
          e(R.XAxis, {dataKey:"year", tick:{fontSize:11},
            ticks:[1991,1995,2000,2005,2010,2015,2020]}),
          e(R.YAxis, {tick:{fontSize:11}, domain:["dataMin - 15", "dataMax + 15"]}),
          e(R.Tooltip, {formatter: v => [Math.round(v) + " days", "Total gray"]}),
          e(R.ReferenceLine, {y: avg.total, stroke:"#5b6670", strokeDasharray:"5 5"}),
          e(R.Line, {dataKey:"total", name:"Total gray", stroke:"#2f7fc4",
            strokeWidth:2, isAnimationActive:false,
            dot: (p) => p.payload.year === cur.year
              ? e("circle", {key:p.key, cx:p.cx, cy:p.cy, r:6,
                  fill:"#c47f2f", stroke:"#fff", strokeWidth:2})
              : e("circle", {key:p.key, cx:p.cx, cy:p.cy, r:2.5, fill:"#2f7fc4"})}))),
      e("p", {className:"muted"},
        "Dashed line is the 30-year average; the orange dot is the replay year. Individual years vary a lot; a single gray year is weather, not climate."));
  }
  window.renderDetail = function(cityRow, data){
    if(!detailRoot)
      detailRoot = ReactDOM.createRoot(document.getElementById("detail-body"));
    detailRoot.render(e(Detail, {city: cityRow, data: data,
      key: cityRow.city + cityRow.state}));
  };
})();
'''

CSS = TEMPLATE.split("<style>")[1].split("</style>")[0]
SITE = "https://ctrimm.github.io/gray-sky-cities"
MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July",
               "August", "September", "October", "November", "December"]
MONTH_DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]

CITY_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns=%27http://www.w3.org/2000/svg%27 viewBox=%270 0 16 16%27%3E%3Crect width=%2716%27 height=%2716%27 rx=%273%27 fill=%27%235b6670%27/%3E%3Crect width=%278%27 height=%2716%27 rx=%273%27 fill=%27%232f7fc4%27/%3E%3C/svg%3E">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<meta name="description" content="__DESC__">
<link rel="canonical" href="__CANON__">
<style>__CSS__</style>
</head>
<body>
<main>
<a class="backlink" href="../../">&larr; All 190 cities</a>
<h1>__HEADING__</h1>
<p class="lede">__SUMMARY__</p>
<p>__DETAIL_TEXT__</p>
<p><a href="__COMPARE_HREF__">Compare __CITY__ with other cities</a> &middot;
<a href="../../">See the full ranking, map, and table</a></p>
<section class="card" aria-label="Seasonal detail">
<div id="detail-body"><p class="muted">Loading seasonal data...</p></div>
</section>
<div class="card caveats">
<strong>How to read this.</strong> Every day of 1991-2020 lands in exactly one bucket
under a priority rule: snow (at least 0.1 in) first, then rain (at least 0.01 in with
no measurable snow), then dry overcast, partly cloudy, or blue/clear by average
daylight sky cover. Buckets sum to 365 by construction, not as an official NOAA
count. Sky cover comes mostly from ASOS ceilometers at the airport station, which
see clouds below about 12,000 feet, so blue days run higher than in the older
human-observer NOAA table. Method and sources are on the
<a href="../../">main page</a> and in the
<a href="https://github.com/ctrimm/gray-sky-cities">repository</a>.</div>
<nav class="prevnext" aria-label="Neighboring cities by total gray">
<span>__PREV__</span><span>__NEXT__</span>
</nav>
<footer>Built from NOAA and Census public data. Rankings are reproducible under the
stated choices, not official NOAA counts.</footer>
</main>
<script src="../../vendor/prop-types.min.js"></script>
<script src="../../vendor/react.production.min.js"></script>
<script src="../../vendor/react-dom.production.min.js"></script>
<script src="../../vendor/Recharts.js"></script>
<script>
const CITY = __CITY_JSON__;
const BUCKETS = [
  ["blue","Blue/clear","#2f7fc4"],["partly","Partly cloudy","#b9d6ea"],
  ["dry","Dry overcast","#5b6670"],["rain","Rain","#2e8b6e"],
  ["snow","Snow","#d9e6f2"]];
__DETAIL_JS__
fetch("../../data/monthly-yearly.json").then(r => r.json()).then(all => {
  const d = all[CITY.city + ", " + CITY.state];
  if(window.renderDetail) window.renderDetail(CITY, d);
}).catch(() => {
  document.getElementById("detail-body").innerHTML =
    '<p class="muted">Seasonal data failed to load.</p>';
});
document.addEventListener("keydown", ev => {
  const ae = document.activeElement;
  if(ev.key === "Escape" && !(ae && (ae.tagName === "TEXTAREA" ||
      (ae.tagName === "INPUT" && /text|search/.test(ae.type)))))
    location.href = "../../";
});
</script>
</body>
</html>
"""


def city_page(r, prev_r, next_r, monthly):
    f, c = r["fb"], r["ccd"]
    name = f'{r["city"]}, {r["state"]}'
    d = monthly.get(name, {})
    summary = (
        f'{name} averages {f["total"]:.0f} total gray days a year '
        f'({f["snow"]:.0f} snow, {f["rain"]:.0f} rain, {f["dry"]:.0f} dry overcast), '
        f'with {f["partly"]:.0f} partly cloudy and {f["blue"]:.0f} blue/clear days. '
        f'That ranks #{f["overall"]} of 190 cities from least to most gray, '
        f'#{f["tier_rank"]} among {r["tier"]} cities.')
    detail_text = (
        f'Population {r["pop"]:,} ({r["tier"]} tier, city-proper). '
        f'Weather station: {r["station"]}; {f["coverage"] * 100:.0f}% of days '
        f'1991-2020 were classified. In the older NOAA CCD ledger {r["city"]} '
        f'averages {c["overcast"]:.0f} overcast, {c["partly"]:.0f} partly cloudy, '
        f'and {c["blue"]:.0f} clear days over a {c["years"]}-year record.')
    if d.get("m"):
        shares = [(m[0] + m[1] + m[2]) / MONTH_DAYS[i] for i, m in enumerate(d["m"])]
        gi = max(range(12), key=lambda i: shares[i])
        bi = min(range(12), key=lambda i: shares[i])
        detail_text += (
            f' Seasonally, {MONTH_NAMES[gi]} is the grayest month '
            f'({shares[gi] * 100:.0f}% of days gray) and {MONTH_NAMES[bi]} the '
            f'least gray ({shares[bi] * 100:.0f}%).')
    if d.get("y"):
        totals = [y[5] for y in d["y"]]
        detail_text += (
            f' Year to year, total gray ranged from {min(totals):.0f} days in '
            f'{1991 + totals.index(min(totals))} to {max(totals):.0f} in '
            f'{1991 + totals.index(max(totals))}.')
    prev_html = (f'<a href="../{prev_r["slug"]}/">&larr; Less gray: '
                 f'{prev_r["city"]}, {prev_r["state"]} ({prev_r["fb"]["total"]:.0f})</a>'
                 if prev_r else "")
    next_html = (f'<a href="../{next_r["slug"]}/">Grayer: '
                 f'{next_r["city"]}, {next_r["state"]} ({next_r["fb"]["total"]:.0f}) &rarr;</a>'
                 if next_r else "")
    return (CITY_TEMPLATE
            .replace("__TITLE__", f"{name} gray-sky days: {f['total']:.0f} gray, "
                                  f"{f['blue']:.0f} blue per year")
            .replace("__DESC__", summary)
            .replace("__CANON__", f"{SITE}/city/{r['slug']}/")
            .replace("__CSS__", CSS)
            .replace("__HEADING__", name)
            .replace("__SUMMARY__", summary)
            .replace("__DETAIL_TEXT__", detail_text)
            .replace("__COMPARE_HREF__", f'../../?compare={r["city"]},{r["state"]}')
            .replace("__CITY__", r["city"])
            .replace("__PREV__", prev_html)
            .replace("__NEXT__", next_html)
            .replace("__CITY_JSON__", json.dumps(r, separators=(",", ":")))
            .replace("__DETAIL_JS__", DETAIL_JS))


DOCS.mkdir(exist_ok=True)
html = (TEMPLATE
        .replace("__DATA_JSON__", json.dumps(rows, separators=(",", ":")))
        .replace("__MAP_SVG__", MAP_SVG)
        .replace("__GRADIENT__", GRADIENT))
(DOCS / "index.html").write_text(html, encoding="utf-8")
for png in ["gray-sky-all-cities.png", "gray-sky-five-bucket.png"]:
    shutil.copy(REPO / "assets" / png, DOCS / png)
(DOCS / "data").mkdir(exist_ok=True)
shutil.copy(DATA / "monthly-yearly.json", DOCS / "data/monthly-yearly.json")

monthly = json.loads((DATA / "monthly-yearly.json").read_text(encoding="utf-8"))
city_dir = DOCS / "city"
if city_dir.exists():
    shutil.rmtree(city_dir)
for i, r in enumerate(rows):  # rows are sorted least to most total gray
    page = city_page(r, rows[i - 1] if i else None,
                     rows[i + 1] if i + 1 < len(rows) else None, monthly)
    out = city_dir / r["slug"]
    out.mkdir(parents=True)
    (out / "index.html").write_text(page, encoding="utf-8")

urls = [f"{SITE}/"] + [f"{SITE}/city/{r['slug']}/" for r in rows]
(DOCS / "sitemap.xml").write_text(
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    + "".join(f"<url><loc>{u}</loc></url>\n" for u in urls)
    + "</urlset>\n", encoding="utf-8")
(DOCS / "robots.txt").write_text(
    f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n", encoding="utf-8")
print(f"wrote {DOCS/'index.html'} ({len(html)} bytes), {len(rows)} city pages, "
      "sitemap.xml, robots.txt, copied chart PNGs")
