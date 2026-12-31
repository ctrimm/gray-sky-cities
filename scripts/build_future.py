#!/usr/bin/env python3
"""Generate the /future/ Noctilucent Atlas from forecast.json.

Design: Neon (Antigravity CLI, gemini-4-neon-high) review in NEON_REVIEW.md.
Forecasts: Google TimesFM 2.5 via scripts/forecast_timesfm.py. Statistical
extrapolation, not a climate model; uncertainty is rendered everywhere.

Run after scripts/build_site.py (it appends future URLs to the sitemap).
"""
import json
import math
import pathlib
import shutil
import statistics

REPO = pathlib.Path(__file__).resolve().parent.parent
DATA = REPO / "src/gray_sky_mcp/data"
DOCS = REPO / "docs"
FUTURE = DOCS / "future"
SITE = "https://ctrimm.github.io/gray-sky-cities"

fc = json.loads((DATA / "forecast.json").read_text(encoding="utf-8"))
cities = fc["cities"]
# least -> most observed gray (matches map dot order in future-app.js)
rows = sorted(cities.items(), key=lambda kv: kv[1]["obs"]["total"])
summary = []
for slug, c in rows:
    summary.append({
        "slug": slug, "city": c["city"], "state": c["state"],
        "tier": c["tier"], "pop": c["pop"], "lat": c["lat"], "lon": c["lon"],
        "cov": c["cov"], "obs": c["obs"], "f2032": c["f2032"],
        "f2052": c["f2052"],
    })
series = {slug: {"obs_y": c["obs_y"], "fc_y": c["fc_y"], "m_obs": c["m_obs"],
                 "m_2032": c["m_2032"], "m_2052": c["m_2052"]}
          for slug, c in rows}

# ------------------------------------------------------------- map SVG ---
# Same Albers arrangement as build_site.py, dark variant with halos.

def albers(lon0, lat0, phi1, phi2):
    p1, p2, p0 = map(math.radians, (phi1, phi2, lat0))
    n = 0.5 * (math.sin(p1) + math.sin(p2))
    c = math.cos(p1) ** 2 + 2 * n * math.sin(p1)
    rho = lambda lat: math.sqrt(max(c - 2 * n * math.sin(math.radians(lat)), 0)) / n
    rho0 = rho(lat0)

    def project(lon, lat):
        t = n * math.radians(lon - lon0)
        r = rho(lat)
        return (r * math.sin(t), rho0 - r * math.cos(t))
    return project


PROJ = {"conus": albers(-96, 37.5, 29.5, 45.5),
        "ak": albers(-154, 58.5, 55, 65),
        "hi": albers(-157, 19.9, 8, 18)}
REGION = {"02": "ak", "15": "hi"}
MAP_W, MAP_H = 960, 600
RAMP = [(48, (56, 152, 236)), (115, (107, 184, 232)), (175, (159, 176, 196)),
        (235, (108, 122, 140)), (292, (59, 70, 87))]


def ramp_color(v):
    v = max(48, min(292, v))
    for (v0, c0), (v1, c1) in zip(RAMP, RAMP[1:]):
        if v <= v1:
            t = (v - v0) / (v1 - v0)
            rgb = tuple(round(a + (b - a) * t) for a, b in zip(c0, c1))
            return "#%02x%02x%02x" % rgb
    return "#3b4657"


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
        if geom["id"] in ("60", "66", "69", "72", "78"):
            continue
        polys = geom["arcs"] if geom["type"] == "MultiPolygon" else [geom["arcs"]]
        states.append({"id": geom["id"], "name": geom["properties"]["name"],
                       "region": REGION.get(geom["id"], "conus"),
                       "polys": [[ring(r) for r in poly] for poly in polys]})
    return states


def fit_transform(points, box):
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
    boxes = {"conus": (4, 0, MAP_W - 8, 508),
             "ak": (2, MAP_H - 172, 238, 168),
             "hi": (246, MAP_H - 112, 152, 108)}
    tf = {r: fit_transform(projected[r], boxes[r]) for r in PROJ}

    def path_d(polys, tf_cur):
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

    parts = [f'<svg id="futuremap" viewBox="0 0 {MAP_W} {MAP_H}" role="img" '
             'aria-label="Map of the United States with 190 cities colored by '
             'total gray days, scrubbed from 1991 to 2052">',
             '<defs>'
             '<radialGradient id="halo-2032"><stop offset="0%" stop-color="#5cc8ff" '
             'stop-opacity="0.48"/><stop offset="55%" stop-color="#5cc8ff" '
             'stop-opacity="0.18"/><stop offset="100%" stop-color="#5cc8ff" '
             'stop-opacity="0"/></radialGradient>'
             '<radialGradient id="halo-2052"><stop offset="0%" stop-color="#b4a0ff" '
             'stop-opacity="0.48"/><stop offset="55%" stop-color="#b4a0ff" '
             'stop-opacity="0.18"/><stop offset="100%" stop-color="#b4a0ff" '
             'stop-opacity="0"/></radialGradient></defs>']
    for s in states:
        parts.append(f'<path class="state" d="{path_d(s["proj"], tf[s["region"]])}">'
                     f'<title>{s["name"]}</title></path>')
    parts.append('<rect class="inset-box" x="2" y="424" width="240" height="174" rx="8"/>'
                 '<text class="inset-label" x="10" y="440">ALASKA</text>'
                 '<rect class="inset-box" x="246" y="484" width="156" height="114" rx="8"/>'
                 '<text class="inset-label" x="254" y="500">HAWAII</text>')
    radius = {"small": 3.4, "mid": 4.4, "large": 5.6}
    halos, hits, dots = [], [], []
    for slug, c in rows:
        region = {"AK": "ak", "HI": "hi"}.get(c["state"], "conus")
        x, y = tf[region](PROJ[region](c["lon"], c["lat"]))
        halos.append(f'<circle class="halo" cx="{x:.1f}" cy="{y:.1f}" r="0" opacity="0"/>')
        hits.append(f'<circle class="hit" cx="{x:.1f}" cy="{y:.1f}" r="18"/>')
        dots.append(
            f'<circle class="dot" cx="{x:.1f}" cy="{y:.1f}" r="{radius[c["tier"]]}" '
            f'fill="{ramp_color(c["f2032"]["q"][2])}" tabindex="0" role="link" '
            f'aria-label="{c["city"]}, {c["state"]}: {c["obs"]["total"]:.0f} gray days '
            f'1991-2020, {c["f2032"]["q"][2]:.0f} extrapolated for 2032. '
            f'Open city forecast.">'
            f'<title>{c["city"]}, {c["state"]}</title></circle>')
    parts += ['<g id="map-halos">'] + halos + ['</g><g id="map-hits">'] + hits + \
             ['</g><g id="map-dots">'] + dots + ['</g></svg>']
    return "".join(parts)


MAP_SVG = build_map_svg()
GRADIENT = ",".join(f"{ramp_color(v)} {round((v - 48) / 244 * 100)}%" for v, _ in RAMP)

TOPBAR = """<header class="topbar">
<span class="brand">Gray-Sky Cities</span>
<nav aria-label="Realm">
<a class="realm" href="{root}">Observed 1991-2020</a>
<a class="realm active" href="{future}" aria-current="page">Forecast Atlas</a>
</nav>
<span class="spacer"></span>
<span class="seg" role="group" aria-label="Forecast horizon">
<button data-horizon-btn="2032" aria-pressed="true">2032 · Near</button>
<button data-horizon-btn="2052" aria-pressed="false">2052 · Deep</button>
</span>
</header>"""

FAVICON = ("<link rel=\"icon\" href=\"data:image/svg+xml,%3Csvg "
           "xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E"
           "%3Crect width='16' height='16' rx='3' fill='%23090d14'/%3E"
           "%3Ccircle cx='8' cy='8' r='4' fill='%235cc8ff'/%3E%3C/svg%3E\">")

INDEX_TEMPLATE = """<!DOCTYPE html>
<html lang="en" data-horizon="2032">
<head>
<meta charset="utf-8">
__FAVICON__
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Forecast Atlas: gray-sky cities in 2032 and 2052 (TimesFM extrapolation)</title>
<meta name="description" content="TimesFM statistical extrapolation of 1991-2020 NOAA gray-sky records for 190 U.S. cities to 2032 and 2052, with 80% prediction intervals. Not a climate model.">
<link rel="canonical" href="__SITE__/future/">
<link rel="stylesheet" href="future.css">
</head>
<body>
__TOPBAR__
<main>
<section class="hero">
<div>
<p class="eyebrow">Gray-sky cities · TimesFM extrapolation atlas · 190 NOAA stations</p>
<h1>How gray could U.S. skies look in 2032 and 2052?</h1>
<p class="subhead">We fed thirty years of daily NOAA sky-cover and precipitation
records (1991-2020) for 190 U.S. cities into Google's TimesFM time-series
foundation model to extrapolate each city's five sky buckets forward. Every
median comes with an 80% prediction interval, because in weather history the
range is the honest answer.</p>
<div class="telemetry">
<div class="stat"><div class="v" id="stat-shift">-</div>
<div class="k">Median city shift, <span class="horizon-year">2032</span> vs 1991-2020</div></div>
<div class="stat"><div class="v" id="stat-clear">-</div>
<div class="k">Cities whose 80% interval clears their average</div></div>
<div class="stat"><div class="v" id="stat-width">-</div>
<div class="k">Median 80% interval half-width</div></div>
</div>
</div>
<aside class="plaque" aria-label="What this forecast is and is not">
<h2>Statistical extrapolation, not a climate model</h2>
<svg class="fold-schematic" viewBox="0 0 320 64" aria-hidden="true">
<line x1="8" y1="40" x2="150" y2="36" stroke="#e2eaf4" stroke-width="2"/>
<line x1="150" y1="8" x2="150" y2="56" stroke="#f0b454" stroke-dasharray="4 3"/>
<path d="M150,36 L312,14 L312,54 Z" fill="rgba(92,200,255,.14)"/>
<line x1="150" y1="36" x2="312" y2="34" stroke="#5cc8ff" stroke-width="2" stroke-dasharray="6 3"/>
<text x="8" y="60" fill="#a8b7ca" font-size="9" font-family="monospace">1991-2020 OBSERVED</text>
<text x="196" y="60" fill="#a8b7ca" font-size="9" font-family="monospace">2021-2052 EXTRAPOLATED FAN</text>
</svg>
<p>TimesFM reads each city's 1991-2020 station series as a numerical sequence
and projects its statistical patterns forward. It knows nothing about physics,
greenhouse gas pathways, ocean oscillations, or regional warming feedbacks.</p>
<ul>
<li><strong>What this shows:</strong> where each city's historical cloud and
precipitation trends point if statistical dynamics continue, and how wide the
uncertainty grows by 2032 and 2052.</li>
<li><strong>What this is not:</strong> a physical climate projection like CMIP6
or the National Climate Assessment. An 80% band crossing zero is honest
statistical fog, not a forecast.</li>
<li><strong>Why intervals widen:</strong> thirty annual observations are a short
baseline for noisy weather. By 2052, compounding variance outweighs small trend
slopes in most cities. Instrument changes (human observers to ASOS
ceilometers) also contaminate the trends being extrapolated.</li>
</ul>
</aside>
</section>

<h2>The map, 1991 to 2052</h2>
<p>Scrub or play through observed years into the extrapolation. After 2020 each
city blooms an uncertainty halo sized by its 80% interval: mistier means less
certain. Switch the encoding to see shift versus the 1991-2020 average, or
interval width itself.</p>
<div class="mapstage">
<div class="map-hud tl"><span class="year-readout" id="year-readout">2032</span>
<span class="regime fc" id="regime-pill">EXTRAPOLATED · TIMESFM</span></div>
<div class="map-hud tr"><span class="seg" role="group" aria-label="Map encoding">
<button data-metric="total" aria-pressed="true">Total gray</button>
<button data-metric="delta" aria-pressed="false">Shift</button>
<button data-metric="pi" aria-pressed="false">Uncertainty</button>
</span></div>
__MAP_SVG__
<div id="maptip" role="status"></div>
<div class="gradbar" style="background:linear-gradient(90deg,__GRADIENT__)"></div>
<div class="gradlabels"><span>48 gray days</span><span>total gray days per year</span><span>292</span></div>
<div class="inspector" id="inspector"></div>
<div class="scrubber">
<div class="scrub-row">
<button class="btn primary" id="play-btn">Play</button>
<span class="seg" role="group" aria-label="Playback speed">
<button data-speed="0.5" aria-pressed="false">0.5x</button>
<button data-speed="1" aria-pressed="true">1x</button>
<button data-speed="2" aria-pressed="false">2x</button>
<button data-speed="4" aria-pressed="false">4x</button>
</span>
<div class="scrub-track">
<div class="scrub-rail"></div><div class="scrub-fill" id="scrub-fill"></div>
<div class="scrub-fold"></div><div class="scrub-thumb" id="scrub-thumb"></div>
<input type="range" id="year-range" min="1991" max="2052" step="1" value="2032"
aria-label="Year, 1991 observed to 2052 extrapolated">
</div>
</div>
<div class="scrub-ticks" aria-hidden="true">
<span style="left:0%">1991</span><span style="left:14.8%">2000</span>
<span style="left:31.1%">2010</span><span style="left:47.5%">2020</span>
<span style="left:67.2%">2032</span><span style="left:100%">2052</span>
</div>
<div class="bookmarks">
<button class="btn" data-bookmark="avg">1991-2020 avg</button>
<button class="btn" data-bookmark="2020">2020</button>
<button class="btn" data-bookmark="2032">2032</button>
<button class="btn" data-bookmark="2052">2052</button>
<span class="muted small" id="baseline-note"></span>
</div>
<p class="sr-only" aria-live="polite" id="scrub-live"></p>
</div>
</div>

<h2>Shifting skies</h2>
<p>Biggest projected moves in <span class="horizon-year">2032</span>, ranked by
median shift. The bar is the 80% interval, the bright core the 50% interval,
the dot the median. Hollow dots cross zero: no statistically distinct shift.</p>
<div class="controls">
<span class="seg" role="group" aria-label="Size tier">
<button data-shift-tier="all" aria-pressed="true">All</button>
<button data-shift-tier="small" aria-pressed="false">Small</button>
<button data-shift-tier="mid" aria-pressed="false">Mid-size</button>
<button data-shift-tier="large" aria-pressed="false">Large</button>
</span>
<button class="btn" id="confident-toggle" aria-pressed="false">Stronger signals only (80% PI clears zero)</button>
</div>
<p class="muted small" id="shift-note"></p>
<div class="shift-grid">
<section class="panel"><h3>Projected clearer</h3><div id="shift-clearer"></div></section>
<section class="panel"><h3>Projected grayer</h3><div id="shift-grayer"></div></section>
</div>

<h2 id="compare">Compare trajectories</h2>
<p>Up to four cities, observed 1991-2020 and extrapolated to 2052 with 80%
bands. Selections are shareable in the URL.</p>
<div class="controls">
<input type="search" id="compare-search" placeholder="Add a city..." aria-label="Add a city to compare">
<span id="compare-results"></span>
</div>
<div class="chips" id="compare-chips"></div>
<div class="chartbox"><div id="compare-chart"><p class="muted" style="padding:12px">Loading trajectories...</p></div></div>
<div class="tablewrap" style="max-height:none"><div id="compare-table"></div></div>
<p class="micro">TimesFM statistical extrapolation from 1991-2020 NOAA station
data (not a physical climate model). Intervals crossing zero indicate no
statistically distinct shift from the historical mean.</p>

<h2>All 190 cities, <span class="horizon-year">2032</span> explorer</h2>
<div class="controls">
<input type="search" id="explorer-search" placeholder="Search cities..." aria-label="Search cities">
<span class="seg" role="group" aria-label="Size tier">
<button data-table-tier="all" aria-pressed="true">All</button>
<button data-table-tier="small" aria-pressed="false">Small</button>
<button data-table-tier="mid" aria-pressed="false">Mid-size</button>
<button data-table-tier="large" aria-pressed="false">Large</button>
</span>
</div>
<div class="tablewrap">
<table id="explorer">
<thead><tr>
<th class="city" data-sort="city">City</th>
<th data-sort="pop" data-col="pop">Pop.</th>
<th data-col="tier">Tier</th>
<th data-sort="obs" data-col="obs">1991-2020 gray</th>
<th data-sort="median"><span class="horizon-year">2032</span> median</th>
<th data-sort="delta">Shift [80% PI]</th>
<th data-sort="rank" data-col="rank">Rank</th>
<th>Whisker (avg tick, median dot, 80% PI)</th>
</tr></thead>
<tbody id="explorer-body"></tbody>
</table>
</div>

<h2>Model card and provenance</h2>
<div class="panel">
<p><strong>Model:</strong> __MODEL__. <strong>Inputs:</strong> per city, the
1991-2020 yearly five-bucket series and total-gray series (30 points) plus the
monthly total-gray series (360 points) from the
<a href="../">observed ranking</a>. <strong>Outputs:</strong> quantile forecasts
2021-2052; bucket composition is anchored to the total-gray median and
renormalized to sum to 365. Seasonal shape comes from the monthly model.</p>
<p><strong>Limits:</strong> thirty annual observations, weather noise,
instrument changes from human observers to ASOS ceilometers, airport stations,
and no physical climate drivers. Treat 2052 especially as a statement about
uncertainty, not a prediction. Full method, design review, and data:
<a href="https://github.com/ctrimm/gray-sky-cities">repository</a>,
<a href="../data/forecast.json">forecast.json</a>,
<a href="NEON_REVIEW.md">Neon design review</a>.</p>
</div>
<footer>Forecast Atlas is a statistical extrapolation of public NOAA and Census
data with Google's TimesFM. Not a climate projection. Observed record:
<a href="../">gray-sky cities 1991-2020</a>.</footer>
</main>
<script src="../vendor/prop-types.min.js"></script>
<script src="../vendor/react.production.min.js"></script>
<script src="../vendor/react-dom.production.min.js"></script>
<script src="../vendor/Recharts.js"></script>
<script>window.FUTURE_SUMMARY=__SUMMARY_JSON__;</script>
<script src="future-app.js"></script>
</body>
</html>
"""

CITY_TEMPLATE = """<!DOCTYPE html>
<html lang="en" data-horizon="2032">
<head>
<meta charset="utf-8">
__FAVICON__
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<meta name="description" content="__DESC__">
<link rel="canonical" href="__CANON__">
<link rel="stylesheet" href="../../future.css">
</head>
<body>
__TOPBAR__
<main>
<p style="margin-top:20px"><a href="../../">&larr; Forecast Atlas</a> ·
<a href="../../../city/__SLUG__/">View 1991-2020 observed page</a></p>
<p class="eyebrow">__TIER__ city · pop. __POP__ · station __STATION__ · coverage __COV__%</p>
<h1>__HEADING__</h1>
<p class="subhead">__SUMMARY__</p>
<div class="triad">
<div class="card"><div class="lab">1991-2020 observed</div>
<div class="big">__OBS_TOTAL__</div>
<div class="muted small">total gray days/yr · rank #__OBS_RANK__ of 190<br>
year-to-year SD __OBS_SD__ d</div></div>
<div class="card f32"><div class="lab">2032 extrapolation</div>
<div class="big">__F32_MED__</div>
<div class="muted small">80% PI __F32_PI__ · shift __F32_SHIFT__ d<br>
P(grayer than average) __F32_P__% · rank #__F32_RANK__</div></div>
<div class="card f52"><div class="lab">2052 extrapolation</div>
<div class="big">__F52_MED__</div>
<div class="muted small">80% PI __F52_PI__ · shift __F52_SHIFT__ d<br>
P(grayer than average) __F52_P__% · rank #__F52_RANK__</div></div>
</div>
<div class="epistemic-strip">__EPISTEMIC__</div>

<h2>Trajectory 1991-2052</h2>
<p>Solid line: observed yearly total gray. Dashed line and nested bands:
TimesFM median with 50% and 80% prediction intervals. The amber fold at 2020
is where observation ends.</p>
<div class="chartbox"><div id="fan-chart"><p class="muted" style="padding:12px">Loading trajectory...</p></div></div>

<h2>Five-bucket composition shift</h2>
<p>Observed versus extrapolated bucket medians, gray buckets contiguous on the
left. White whiskers mark the 80% interval for total gray; the dashed line is
the 1991-2020 average.</p>
<div class="chartbox"><div id="bucket-chart"></div></div>
__BUCKET_TABLE__

<h2>Seasonal shift, <span class="horizon-year">2032</span></h2>
<p>Gray share of days by month: observed curve versus extrapolated median with
80% ribbon (monthly TimesFM model). Toggle 2032/2052 in the top bar.</p>
<div class="chartbox"><div id="seasonal-chart"></div></div>
<div id="seasonal-strip" style="display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:6px"></div>
<p class="micro">Monthly shift in gray-share percentage points versus 1991-2020.</p>

<p style="margin-top:28px"><a href="../../?compare=__SLUG__">Compare __CITY__ in the Forecast Atlas</a></p>
<nav class="prevnext" aria-label="Neighboring cities by 2032 projected gray">
<span>__PREV__</span><span>__NEXT__</span>
</nav>
<footer>TimesFM statistical extrapolation from 1991-2020 NOAA station data (not
a physical climate model). Intervals crossing the historical average indicate
no statistically distinct shift.</footer>
</main>
<script src="../../../vendor/prop-types.min.js"></script>
<script src="../../../vendor/react.production.min.js"></script>
<script src="../../../vendor/react-dom.production.min.js"></script>
<script src="../../../vendor/Recharts.js"></script>
<script>window.CITY_FC=__CITY_JSON__;</script>
<script src="../../future-city.js"></script>
</body>
</html>
"""


def signed(v):
    return f"{v:+.0f}"


def city_page(slug, c, prev_c, next_c):
    name = f'{c["city"]}, {c["state"]}'
    f32, f52 = c["f2032"], c["f2052"]
    summary = (
        f'{name} averaged {c["obs"]["total"]:.0f} total gray days a year in '
        f'1991-2020. TimesFM extrapolates a median of {f32["q"][2]:.0f} in 2032 '
        f'(80% PI {f32["q"][0]:.0f}-{f32["q"][4]:.0f}) and {f52["q"][2]:.0f} in '
        f'2052 (80% PI {f52["q"][0]:.0f}-{f52["q"][4]:.0f}).')
    clears32 = f32["q"][0] > c["obs"]["total"] or f32["q"][4] < c["obs"]["total"]
    clears52 = f52["q"][0] > c["obs"]["total"] or f52["q"][4] < c["obs"]["total"]
    epi = (
        f'Historical year-to-year standard deviation is {c["obs"]["sd"]:.0f} gray '
        f'days. The 2032 80% interval '
        f'{"clears" if clears32 else "overlaps"} the 1991-2020 average and the '
        f'2052 interval {"clears" if clears52 else "overlaps"} it: '
        + ("a comparatively distinct statistical signal."
           if clears32 and clears52 else
           "treat the median shift as weak signal inside wide statistical fog."))
    if c["cov"] < 0.90:
        epi += (f' Station coverage in 1991-2020 was {c["cov"]*100:.0f}%; missing '
                'days add uncertainty beyond the plotted band.')
    bucket_names = ["Snow", "Rain", "Dry overcast", "Partly cloudy", "Blue/clear"]
    bt = ['<div class="tablewrap" style="max-height:none"><table><thead><tr>'
          '<th class="city">Bucket</th><th>1991-2020</th><th>2032</th>'
          '<th>2052</th></tr></thead><tbody>']
    for i, bn in enumerate(bucket_names):
        bt.append(f'<tr><td class="city">{bn}</td><td>{c["obs"]["b"][i]:.0f}</td>'
                  f'<td>{f32["b"][i]:.0f} ({signed(f32["b"][i]-c["obs"]["b"][i])})</td>'
                  f'<td>{f52["b"][i]:.0f} ({signed(f52["b"][i]-c["obs"]["b"][i])})</td></tr>')
    bt.append("</tbody></table></div>")
    prev_html = (f'<a href="../{prev_c[0]}/">&larr; Less gray in 2032: '
                 f'{prev_c[1]["city"]}, {prev_c[1]["state"]} '
                 f'({prev_c[1]["f2032"]["q"][2]:.0f})</a>' if prev_c else "")
    next_html = (f'<a href="../{next_c[0]}/">Grayer in 2032: '
                 f'{next_c[1]["city"]}, {next_c[1]["state"]} '
                 f'({next_c[1]["f2032"]["q"][2]:.0f}) &rarr;</a>' if next_c else "")
    city_json = {"slug": slug, "city": c["city"], "state": c["state"],
                 "obs": c["obs"], "f2032": f32, "f2052": f52}
    return (CITY_TEMPLATE
            .replace("__FAVICON__", FAVICON)
            .replace("__TOPBAR__", TOPBAR.format(root="../../../", future="../../"))
            .replace("__TITLE__", f"{name} in 2032 and 2052: gray-sky forecast "
                                  f"({f32['q'][2]:.0f} gray days, TimesFM extrapolation)")
            .replace("__DESC__", summary)
            .replace("__CANON__", f"{SITE}/future/city/{slug}/")
            .replace("__SLUG__", slug)
            .replace("__TIER__", c["tier"].capitalize())
            .replace("__POP__", f'{c["pop"]:,}')
            .replace("__STATION__", c["station"])
            .replace("__COV__", f'{c["cov"]*100:.0f}')
            .replace("__HEADING__", name)
            .replace("__SUMMARY__", summary)
            .replace("__OBS_TOTAL__", f'{c["obs"]["total"]:.0f}')
            .replace("__OBS_RANK__", str(c["obs"]["rank"]))
            .replace("__OBS_SD__", f'{c["obs"]["sd"]:.0f}')
            .replace("__F32_MED__", f'{f32["q"][2]:.0f}')
            .replace("__F32_PI__", f'{f32["q"][0]:.0f}-{f32["q"][4]:.0f}')
            .replace("__F32_SHIFT__", signed(f32["q"][2] - c["obs"]["total"]))
            .replace("__F32_P__", f'{f32["p_grayer"]*100:.0f}')
            .replace("__F32_RANK__", str(f32["rank"]))
            .replace("__F52_MED__", f'{f52["q"][2]:.0f}')
            .replace("__F52_PI__", f'{f52["q"][0]:.0f}-{f52["q"][4]:.0f}')
            .replace("__F52_SHIFT__", signed(f52["q"][2] - c["obs"]["total"]))
            .replace("__F52_P__", f'{f52["p_grayer"]*100:.0f}')
            .replace("__F52_RANK__", str(f52["rank"]))
            .replace("__EPISTEMIC__", epi)
            .replace("__BUCKET_TABLE__", "".join(bt))
            .replace("__CITY__", c["city"])
            .replace("__PREV__", prev_html)
            .replace("__NEXT__", next_html)
            .replace("__CITY_JSON__", json.dumps(city_json, separators=(",", ":"))))


def main():
    FUTURE.mkdir(parents=True, exist_ok=True)
    for asset in ("future.css", "future-app.js", "future-city.js"):
        shutil.copy(REPO / "scripts/future" / asset, FUTURE / asset)
    neon = REPO / "NEON_REVIEW.md"
    if neon.exists():
        shutil.copy(neon, FUTURE / "NEON_REVIEW.md")
    (DOCS / "data").mkdir(exist_ok=True)
    shutil.copy(DATA / "forecast.json", DOCS / "data/forecast.json")
    (DOCS / "data/future-series.json").write_text(
        json.dumps(series, separators=(",", ":")), encoding="utf-8")

    html = (INDEX_TEMPLATE
            .replace("__FAVICON__", FAVICON)
            .replace("__SITE__", SITE)
            .replace("__TOPBAR__", TOPBAR.format(root="../", future="./"))
            .replace("__MAP_SVG__", MAP_SVG)
            .replace("__GRADIENT__", GRADIENT)
            .replace("__MODEL__", fc["model"])
            .replace("__SUMMARY_JSON__",
                     json.dumps(summary, separators=(",", ":"))))
    (FUTURE / "index.html").write_text(html, encoding="utf-8")

    by_2032 = sorted(rows, key=lambda kv: kv[1]["f2032"]["q"][2])
    city_dir = FUTURE / "city"
    if city_dir.exists():
        shutil.rmtree(city_dir)
    for i, (slug, c) in enumerate(by_2032):
        page = city_page(slug, c, by_2032[i - 1] if i else None,
                         by_2032[i + 1] if i + 1 < len(by_2032) else None)
        out = city_dir / slug
        out.mkdir(parents=True)
        (out / "index.html").write_text(page, encoding="utf-8")

    # Append future URLs to sitemap (build_site.py regenerates the base).
    sitemap = DOCS / "sitemap.xml"
    if sitemap.exists():
        text = sitemap.read_text(encoding="utf-8")
        if "/future/" not in text:
            extra = "".join(
                f"<url><loc>{u}</loc></url>\n"
                for u in [f"{SITE}/future/"] +
                [f"{SITE}/future/city/{slug}/" for slug, _ in rows])
            sitemap.write_text(text.replace("</urlset>", extra + "</urlset>"),
                               encoding="utf-8")
    print(f"wrote {FUTURE/'index.html'} ({len(html)} bytes), {len(rows)} future "
          f"city pages, future-series.json "
          f"({(DOCS/'data/future-series.json').stat().st_size} bytes)")


if __name__ == "__main__":
    main()
