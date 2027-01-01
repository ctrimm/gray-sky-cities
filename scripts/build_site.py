#!/usr/bin/env python3
"""Generate the unified GitHub Pages site in docs/.

One site, one identity: the Noctilucent Atlas dark twilight design (Neon
review, NEON_REVIEW.md) covers both the observed 1991-2020 record and the
TimesFM extrapolation to 2032/2052. This builder generates everything:

- docs/index.html - hero + epistemic honesty plaque, map with 1991-2052
  year scrubber (regime pill flips at 2020, uncertainty halos in forecast
  years, Total/Shift/Uncertainty encodings), Recharts overall + by-tier
  rankings, Shifting Skies dumbbells, compare (bucket bars + trajectories
  with 80% bands, shareable ?compare=), sticky-header data table with
  search/sort/tier filter/CCD toggle plus 2032 and 2052 median [80% PI]
  columns, Pittsburgh callout, caveats/sources, downloadable PNGs.
- docs/city/<slug>/index.html - observed seasonal/heatmap/replay plus a
  forecast section (id="forecast": horizon triad, fan chart, bucket
  composition shift, seasonal ribbon), prev/next by observed gray.
- docs/future/index.html and docs/future/city/<slug>/index.html -
  meta-refresh redirects into the unified site (the old /future/ Forecast
  Atlas URLs keep working). No other /future/ assets are emitted.
- docs/assets/{atlas.css,atlas-home.js,atlas-city.js} copied from
  scripts/site/; docs/data/{forecast.json,future-series.json,
  monthly-yearly.json}; sitemap.xml (191 URLs, no /future/), robots.txt.

Forecasts are a statistical extrapolation, not a climate projection;
intervals are rendered wherever a forecast number appears. Re-run after
regenerating data or charts. scripts/build_future.py is retired and just
delegates here.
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
SITE = "https://ctrimm.github.io/gray-sky-cities"


def read_csv(name):
    with open(DATA / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


fb = read_csv("gray-sky-five-bucket.csv")
ccd = read_csv("gray-sky-rankings.csv")
assert len(fb) == len(ccd) == 190
forecast = json.loads((DATA / "forecast.json").read_text(encoding="utf-8"))
fc_cities = forecast["cities"]
monthly = json.loads((DATA / "monthly-yearly.json").read_text(encoding="utf-8"))

fb_sorted = sorted(fb, key=lambda r: float(r["total_gray"]))
fb_overall = {(r["city"], r["state"]): i + 1 for i, r in enumerate(fb_sorted)}
ccd_sorted = sorted(ccd, key=lambda r: float(r["overcast_cloudy_days"]))
ccd_overall = {(r["city"], r["state"]): i + 1 for i, r in enumerate(ccd_sorted)}
ccd_by_key = {(r["city"], r["state"]): r for r in ccd}


def slugify(city, state):
    base = re.sub(r"[^a-z0-9]+", "-", city.lower()).strip("-")
    st = "dc" if state == "D.C." else state.lower()
    return f"{base}-{st}"


def fc_summary(c):
    def horizon(h):
        return {"q": [round(v, 1) for v in h["q"]],
                "b": [round(v, 1) for v in h["b"]],
                "p": round(h["p_grayer"], 3), "rank": h["rank"]}
    return {"sd": round(c["obs"]["sd"], 1),
            "f2032": horizon(c["f2032"]), "f2052": horizon(c["f2052"])}


rows = []
for r in fb_sorted:  # least -> most observed total gray (map dot order)
    key = (r["city"], r["state"])
    c = ccd_by_key[key]
    slug = slugify(r["city"], r["state"])
    assert slug in fc_cities, f"no forecast for {slug}"
    rows.append({
        "city": r["city"], "state": r["state"], "tier": r["tier"],
        "slug": slug,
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
        "fc": fc_summary(fc_cities[slug]),
    })
assert len(rows) == len(fc_cities) == 190
by_slug = {r["slug"]: r for r in rows}

# Year-by-year series for the map scrubber + compare trajectories,
# lazy-fetched by the homepage. City pages embed only their own slice.
series = {slug: {"obs_y": c["obs_y"], "fc_y": c["fc_y"], "m_obs": c["m_obs"],
                 "m_2032": c["m_2032"], "m_2052": c["m_2052"]}
          for slug, c in fc_cities.items()}

# ---------------------------------------------------------------- US map ---
# Albers conic projection, d3 geoAlbersUsa arrangement: CONUS plus Alaska
# (0.35 scale) and Hawaii insets along the bottom. State outlines are
# decoded from the vendored us-atlas topojson and projected here so the
# page needs no geo libraries at runtime. Dark variant with uncertainty
# halos (halo radius/opacity driven by atlas-home.js in forecast years).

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
REGION = {"02": "ak", "15": "hi"}  # FIPS: Alaska, Hawaii; 72 Puerto Rico skipped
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
        if geom["id"] in ("60", "66", "69", "72", "78"):  # territories
            continue
        polys = geom["arcs"] if geom["type"] == "MultiPolygon" else [geom["arcs"]]
        states.append({"id": geom["id"], "name": geom["properties"]["name"],
                       "region": REGION.get(geom["id"], "conus"),
                       "polys": [[ring(r) for r in poly] for poly in polys]})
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

    parts = [f'<svg id="atlasmap" viewBox="0 0 {MAP_W} {MAP_H}" role="img" '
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
    for r in rows:  # least gray first so grayest dots draw on top
        region = {"AK": "ak", "HI": "hi"}.get(r["state"], "conus")
        x, y = tf[region](PROJ[region](r["lon"], r["lat"]))
        f32 = r["fc"]["f2032"]["q"]
        halos.append(f'<circle class="halo" cx="{x:.1f}" cy="{y:.1f}" r="0" opacity="0"/>')
        # Invisible larger hit circles go under all dots so a neighbor's
        # hit area never steals an exact click on a dot.
        hits.append(f'<circle class="hit" cx="{x:.1f}" cy="{y:.1f}" r="18"/>')
        dots.append(
            f'<circle class="dot" cx="{x:.1f}" cy="{y:.1f}" r="{radius[r["tier"]]}" '
            f'fill="{ramp_color(f32[2])}" tabindex="0" role="link" '
            f'aria-label="{r["city"]}, {r["state"]}: {r["fb"]["total"]:.0f} gray days '
            f'1991-2020, {f32[2]:.0f} extrapolated for 2032 (80% PI '
            f'{f32[0]:.0f}-{f32[4]:.0f}). Open city page.">'
            f'<title>{r["city"]}, {r["state"]}</title></circle>')
    parts += ['<g id="map-halos">'] + halos + ['</g><g id="map-hits">'] + hits + \
             ['</g><g id="map-dots">'] + dots + ['</g></svg>']
    return "".join(parts)


MAP_SVG = build_map_svg()
GRADIENT = ",".join(f"{ramp_color(v)} {round((v - 48) / 244 * 100)}%"
                    for v, _ in RAMP)
FAVICON = ("<link rel=\"icon\" href=\"data:image/svg+xml,%3Csvg "
           "xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E"
           "%3Crect width='16' height='16' rx='3' fill='%23090d14'/%3E"
           "%3Ccircle cx='8' cy='8' r='4' fill='%235cc8ff'/%3E%3C/svg%3E\">")
MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July",
               "August", "September", "October", "November", "December"]
MONTH_DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


def topbar(root, nav):
    links = ""
    if nav:
        links = ('<nav aria-label="Sections">'
                 '<a class="realm" href="#map">Map</a>'
                 '<a class="realm" href="#rankings">Rankings</a>'
                 '<a class="realm" href="#shifting">Shifting skies</a>'
                 '<a class="realm" href="#compare">Compare</a>'
                 '<a class="realm" href="#table">Table</a></nav>')
    return f"""<header class="topbar">
<a class="brand" href="{root}">Gray-Sky Cities</a>
{links}
<span class="spacer"></span>
<span class="seg" role="group" aria-label="Forecast horizon">
<button data-horizon-btn="2032" aria-pressed="true">2032 · Near</button>
<button data-horizon-btn="2052" aria-pressed="false">2052 · Deep</button>
</span>
</header>"""


INDEX_TEMPLATE = """<!DOCTYPE html>
<html lang="en" data-horizon="2032">
<head>
<meta charset="utf-8">
__FAVICON__
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Gray-sky cities: 190 U.S. cities ranked least to most gray, observed 1991-2020 and extrapolated to 2032 and 2052</title>
<meta name="description" content="190 U.S. cities ranked by gray-sky days (snow, rain, dry overcast, partly cloudy, blue; summing to 365) from NOAA station records 1991-2020, with TimesFM statistical extrapolation to 2032 and 2052 and 80% prediction intervals. Not a climate model.">
<link rel="canonical" href="__SITE__/">
<link rel="stylesheet" href="assets/atlas.css">
</head>
<body>
__TOPBAR__
<main>
<section class="hero">
<div>
<p class="eyebrow">Gray-sky cities · 190 NOAA stations · observed 1991-2020, extrapolated to 2052</p>
<h1>How gray is it, and how gray could it get?</h1>
<p class="subhead">190 U.S. cities ranked from least to most gray, where every
day of the year lands in exactly one of five buckets: <strong>snow, rain, dry
overcast, partly cloudy, or blue/clear</strong>. The buckets sum to 365; total
gray is snow + rain + dry overcast. Then we fed thirty years of daily NOAA
records into Google's TimesFM time-series model to extrapolate each city to
2032 and 2052. Every median comes with an 80% prediction interval, because in
weather history the range is the honest answer.</p>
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
or the National Climate Assessment. An 80% band crossing the historical
average is honest statistical fog, not a forecast. Hollow or muted marks
everywhere on this page mean exactly that.</li>
<li><strong>Why intervals widen:</strong> thirty annual observations are a
short baseline for noisy weather. By 2052, compounding variance outweighs
small trend slopes in most cities. Instrument changes (human observers to
ASOS ceilometers) also contaminate the trends being extrapolated.</li>
</ul>
</aside>
</section>

<p>Rainy and snowy days are usually cloudy too, so the five categories only sum
to 365 under a priority rule applied to daily records, 1991-2020: a day with
measurable snow counts as snow; otherwise a day with measurable rain counts
as rain; otherwise the day is classified by its average daylight sky cover
(overcast, partly cloudy, or blue). Cities are grouped by city-proper
population: small 25,000-99,999 (63 cities), mid-size 100,000-499,999 (91),
large 500,000+ (36). Yuma, Arizona is the least gray city overall at 48 gray
days a year; Hilo, Hawaii is the grayest at 292, almost all rain.</p>

<div class="card caveats">
<strong>Read this before quoting a number.</strong>
<ul>
<li>The universe is cities with a NOAA Comparative Climatic Data station
record, not literally every U.S. city. There is no official sky-cover day
count for every place.</li>
<li>Stations are mostly airports, which can differ from downtown near coasts,
lakes, and mountains.</li>
<li>Sky cover in 1991-2020 comes mostly from ASOS ceilometers, which see
clouds below about 12,000 feet; the older NOAA table came from human
observers seeing the whole sky. That inflates blue days in the interior West
(Tucson: 275 blue here vs 193 clear in the NOAA table). Total gray is more
stable across methods than the blue/partly split, and one-or-two-day rank
gaps are noise.</li>
<li>The 365-day sum is by construction of the priority rule, not an official
NOAA count.</li>
<li>Everything past 2020 is TimesFM statistical extrapolation with 80%
prediction intervals, not a climate projection. No city's 80% interval
clears its 1991-2020 average at either horizon; the intervals are the
headline.</li>
</ul>
</div>

<h2 id="map">The map, 1991 to 2052</h2>
<p>Each dot is a city, colored by total gray days and sized by tier (small,
mid-size, large). Scrub or play through observed years into the extrapolation:
the regime pill flips at 2020, and after 2020 each city blooms an uncertainty
halo sized by its 80% interval; mistier means less certain. Switch the
encoding to see shift versus the 1991-2020 average (muted dots have intervals
crossing that average), or interval width itself. Hover or tap a dot for its
numbers; click to open the city page.</p>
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
<div class="gradlabels"><span>48 gray days (Yuma, AZ)</span><span>total gray days per year</span><span>292 (Hilo, HI)</span></div>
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

<h2 id="rankings">All 190 cities, least to most total gray (1991-2020)</h2>
<div class="legend" aria-hidden="true">
<span><i class="sw" style="background:#3898ec"></i>Blue/clear</span>
<span><i class="sw" style="background:#7fb4dc"></i>Partly cloudy</span>
<span><i class="sw" style="background:#6c7a8c"></i>Dry overcast</span>
<span><i class="sw" style="background:#2eb89b"></i>Rain</span>
<span><i class="sw" style="background:#d6e4f2"></i>Snow</span>
</div>
<div class="chartscroll"><div id="chart-overall"><p class="muted" style="padding:12px">Loading chart...</p></div></div>
<p class="muted">Scroll inside the chart to see all 190 cities. Hover or tap a
bar for the full breakdown; click a bar to open that city's page.</p>

<h2>Least and most gray within each size tier</h2>
<div class="controls">
<span class="seg" id="chartTierSeg" role="group" aria-label="Chart size tier">
<button data-tier="small" aria-pressed="false">Small</button><button data-tier="mid" aria-pressed="true">Mid-size</button><button data-tier="large" aria-pressed="false">Large</button>
</span>
<span class="muted">Eight least gray and eight most gray in the tier.</span>
</div>
<div class="chartbox"><div id="chart-tier"><p class="muted" style="padding:12px">Loading chart...</p></div></div>

<h2 id="shifting">Shifting skies</h2>
<p>Biggest projected moves in <span class="horizon-year">2032</span>, ranked by
median shift versus the 1991-2020 average. The bar is the 80% interval, the
bright core the 50% interval, the dot the median. Hollow dots cross zero: no
statistically distinct shift. Toggle 2032/2052 in the top bar.</p>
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

<h2 id="compare">Compare cities</h2>
<p>Pick up to four cities: observed five-bucket bars, trajectories from 1991
through the 2052 extrapolation with 80% bands, and a side-by-side table. The
selection is in the URL, so a comparison link can be shared. You can also add
a city from the table below with its + button, and click any city name, map
dot, or chart bar to open that city's page.</p>
<div class="controls">
<div class="cmpsearch">
<input type="search" id="cmpq" placeholder="Add a city to compare" aria-label="Add a city to compare" autocomplete="off">
<div class="cmpresults" id="cmpresults"></div>
</div>
<span class="muted" id="cmpmsg"></span>
</div>
<div class="chips" id="cmpchips"></div>
<div class="chartbox"><div id="chart-compare"></div></div>
<div class="chartbox"><div id="compare-chart"><p class="muted" style="padding:12px">Loading trajectories...</p></div></div>
<div class="cmptablewrap"><table class="cmptable" id="cmptable"></table></div>
<p class="micro">Trajectories past 2020 are TimesFM statistical extrapolation
from 1991-2020 NOAA station data (not a physical climate model). Bands are 80%
prediction intervals; intervals crossing the historical average indicate no
statistically distinct shift.</p>

<h2 id="table">Explore the data</h2>
<p>Two observed datasets: the <strong>five-bucket</strong> classification above
(sums to 365), and the <strong>NOAA CCD ledger</strong>, where blue + partly +
overcast sum to about 365 and rain/snow are an overlapping overlay. The last
two columns are the TimesFM extrapolation: median total gray with its 80%
prediction interval, muted when the interval crosses the 1991-2020 average.
Click a column header to sort.</p>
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
<h2>Is Pittsburgh the cloudiest city?</h2>
<p>By overcast days, no: Pittsburgh averages 203 cloudy days in the NOAA
table, behind Juneau (280), Seattle (226), Portland (222), Buffalo (208), and
others. Its reputation comes from sunshine: about 42% of possible sunshine
and roughly 2,021 sunshine hours a year, the fewest of any major U.S. metro
in the NOAA-based rankings that circulate, with only 59 clear days. In the
five-bucket accounting Pittsburgh has 36 blue days and 240 total gray days,
fourth-grayest among mid-size cities behind Syracuse, Anchorage, and
Rochester. Seattle and Portland pile up more fully overcast days; Pittsburgh's
partly cloudy days are darker and its winters are especially sunless.</p>
<p>__PITTSBURGH_FC__ <a href="city/pittsburgh-pa/#forecast">Pittsburgh's
forecast section</a> shows the full fan.</p>
</div>

<h2 id="sources">Sources, method, and model card</h2>
<ul>
<li>Sky ledger and station universe: <a href="https://www.ncei.noaa.gov/products/land-based-station/comparative-climatic-data">NOAA/NCEI Comparative Climatic Data</a> (clear 0-3/10, partly 4-7/10, cloudy 8-10/10 average daylight sky cover; station period of record through 2023).</li>
<li>Hourly sky observations 1991-2020: NOAA Integrated Surface Database, <a href="https://www.ncei.noaa.gov/data/global-hourly/doc/isd-lite-format-document.pdf">ISD-lite format documentation</a> (ISD-lite 1991-2012, full ISD cloud layers 2013-2020).</li>
<li>Daily rain and snow: <a href="https://www.ncei.noaa.gov/data/daily-summaries/doc/GHCND_documentation.pdf">NOAA GHCN-Daily documentation</a> (rain at least 0.01 in with no measurable snow; snow at least 0.1 in).</li>
<li>Population tiers: <a href="https://www.census.gov/data/tables/time-series/demo/popest/2020s-total-cities-and-towns.html">Census Vintage 2025 incorporated-place estimates</a>, July 1, 2025 (Hilo and Kahului use 2020 Census CDP populations).</li>
<li>Map outlines: <a href="https://github.com/topojson/us-atlas">us-atlas</a> state boundaries derived from U.S. Census Bureau TIGER cartographic boundary files, Albers projection with Alaska and Hawaii insets.</li>
</ul>
<div class="panel">
<p><strong>Forecast model:</strong> __MODEL__. <strong>Inputs:</strong> per
city, the 1991-2020 yearly five-bucket series and total-gray series (30
points) plus the monthly total-gray series (360 points).
<strong>Outputs:</strong> quantile forecasts 2021-2052; bucket composition is
anchored to the total-gray median and renormalized to sum to 365. Seasonal
shape comes from the monthly model.</p>
<p><strong>Limits:</strong> thirty annual observations, weather noise,
instrument changes from human observers to ASOS ceilometers, airport stations,
and no physical climate drivers. Treat 2052 especially as a statement about
uncertainty, not a prediction. Statistical extrapolation, not a climate
projection.</p>
</div>
<p>Full methodology, exactness limits, data files
(<a href="data/forecast.json">forecast.json</a>,
<a href="data/future-series.json">future-series.json</a>,
<a href="data/monthly-yearly.json">monthly-yearly.json</a>), build scripts, a
local MCP server for querying the rankings, and the
<a href="https://github.com/ctrimm/gray-sky-cities/blob/main/NEON_REVIEW.md">Neon
design review</a> behind this atlas live in the
<a href="https://github.com/ctrimm/gray-sky-cities">gray-sky-cities
repository</a>.</p>

<h2>Downloadable charts</h2>
<p class="muted">Static versions of the observed rankings, for slides and print.</p>
<p><a href="gray-sky-all-cities.png" download>Download the all-cities chart (PNG)</a></p>
<a href="gray-sky-all-cities.png"><img class="chart" src="gray-sky-all-cities.png" alt="Stacked bars for all 190 cities sorted least to most total gray days, split into blue, partly cloudy, dry overcast, rain, and snow days"></a>
<p><a href="gray-sky-five-bucket.png" download>Download the by-tier chart (PNG)</a></p>
<a href="gray-sky-five-bucket.png"><img class="chart" src="gray-sky-five-bucket.png" alt="Stacked bars showing the eight least gray and eight most gray cities in each size tier"></a>

<footer>Built from NOAA and Census public data. Observed rankings are
reproducible under the stated choices, not official NOAA counts. Forecasts are
TimesFM statistical extrapolation with 80% prediction intervals, not climate
projections.</footer>
</main>
<script src="vendor/prop-types.min.js"></script>
<script src="vendor/react.production.min.js"></script>
<script src="vendor/react-dom.production.min.js"></script>
<script src="vendor/Recharts.js"></script>
<script>window.ATLAS_DATA=__DATA_JSON__;</script>
<script src="assets/atlas-home.js"></script>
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
<link rel="stylesheet" href="../../assets/atlas.css">
</head>
<body>
__TOPBAR__
<main>
<a class="backlink" href="../../">&larr; All 190 cities</a>
<p class="eyebrow">__TIER__ city · pop. __POP__ · station __STATION__ · coverage __COV__%</p>
<h1>__HEADING__</h1>
<p class="subhead">__SUMMARY__</p>
<p>__DETAIL_TEXT__</p>
<p><a href="__COMPARE_HREF__">Compare __CITY__ with other cities</a> ·
<a href="#forecast">Jump to the 2032/2052 forecast</a> ·
<a href="../../">Full ranking, map, and table</a></p>

<section id="observed" aria-label="Observed seasonal detail">
<h2>Observed 1991-2020: seasons, heatmap, replay</h2>
<div class="card">
<div id="detail-body"><p class="muted">Loading seasonal data...</p></div>
</div>
</section>

<section id="forecast" aria-label="Forecast">
<h2>Forecast: statistical extrapolation to 2032 and 2052</h2>
<p>TimesFM extrapolation of this city's 1991-2020 station record.
<strong>Statistical extrapolation, not a climate model</strong>: no physics,
no emissions scenarios. Medians are shown with 80% prediction intervals;
an interval crossing the 1991-2020 average means no statistically distinct
shift.</p>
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

<h3>Trajectory 1991-2052</h3>
<p>Solid line: observed yearly total gray. Dashed line and nested bands:
TimesFM median with 50% and 80% prediction intervals. The amber fold at 2020
is where observation ends.</p>
<div class="chartbox"><div id="fan-chart"><p class="muted" style="padding:12px">Loading trajectory...</p></div></div>

<h3>Five-bucket composition shift</h3>
<p>Observed versus extrapolated bucket medians, gray buckets contiguous on
the left. White whiskers mark the 80% interval for total gray; the dashed
line is the 1991-2020 average.</p>
<div class="chartbox"><div id="bucket-chart"></div></div>
__BUCKET_TABLE__

<h3>Seasonal shift, <span class="horizon-year">2032</span></h3>
<p>Gray share of days by month: observed curve versus extrapolated median
with 80% ribbon (monthly TimesFM model). Toggle 2032/2052 in the top bar.</p>
<div class="chartbox"><div id="seasonal-chart"></div></div>
<div id="seasonal-strip" style="display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:6px"></div>
<p class="micro">Monthly shift in gray-share percentage points versus 1991-2020.</p>
</section>

<div class="card caveats">
<strong>How to read this.</strong> Every day of 1991-2020 lands in exactly one
bucket under a priority rule: snow (at least 0.1 in) first, then rain (at
least 0.01 in with no measurable snow), then dry overcast, partly cloudy, or
blue/clear by average daylight sky cover. Buckets sum to 365 by construction,
not as an official NOAA count. Sky cover comes mostly from ASOS ceilometers
at the airport station, which see clouds below about 12,000 feet, so blue
days run higher than in the older human-observer NOAA table. Everything past
2020 is TimesFM statistical extrapolation with 80% prediction intervals, not
a climate projection. Method and sources are on the
<a href="../../#sources">main page</a> and in the
<a href="https://github.com/ctrimm/gray-sky-cities">repository</a>.</div>
<nav class="prevnext" aria-label="Neighboring cities by total gray">
<span>__PREV__</span><span>__NEXT__</span>
</nav>
<footer>Built from NOAA and Census public data. Rankings are reproducible
under the stated choices, not official NOAA counts. Forecasts are TimesFM
statistical extrapolation, not climate projections.</footer>
</main>
<script src="../../vendor/prop-types.min.js"></script>
<script src="../../vendor/react.production.min.js"></script>
<script src="../../vendor/react-dom.production.min.js"></script>
<script src="../../vendor/Recharts.js"></script>
<script>
window.CITY=__CITY_JSON__;
window.CITY_DETAIL=__DETAIL_JSON__;
window.CITY_FC=__FC_JSON__;
</script>
<script src="../../assets/atlas-city.js"></script>
</body>
</html>
"""


def signed(v):
    return f"{v:+.0f}"


def city_page(r, prev_r, next_r):
    f, c = r["fb"], r["ccd"]
    slug = r["slug"]
    fc = fc_cities[slug]
    f32, f52 = fc["f2032"], fc["f2052"]
    name = f'{r["city"]}, {r["state"]}'
    d = monthly.get(name, {})
    summary = (
        f'{name} averages {f["total"]:.0f} total gray days a year '
        f'({f["snow"]:.0f} snow, {f["rain"]:.0f} rain, {f["dry"]:.0f} dry '
        f'overcast), with {f["partly"]:.0f} partly cloudy and {f["blue"]:.0f} '
        f'blue/clear days. That ranks #{f["overall"]} of 190 cities from least '
        f'to most gray, #{f["tier_rank"]} among {r["tier"]} cities. TimesFM '
        f'extrapolates a median of {f32["q"][2]:.0f} gray days in 2032 '
        f'(80% PI {f32["q"][0]:.0f}-{f32["q"][4]:.0f}) and {f52["q"][2]:.0f} '
        f'in 2052 (80% PI {f52["q"][0]:.0f}-{f52["q"][4]:.0f}); statistical '
        f'extrapolation, not a climate model.')
    detail_text = (
        f'Population {r["pop"]:,} ({r["tier"]} tier, city-proper). '
        f'Weather station: {r["station"]}; {f["coverage"] * 100:.0f}% of days '
        f'1991-2020 were classified. In the older NOAA CCD ledger {r["city"]} '
        f'averages {c["overcast"]:.0f} overcast, {c["partly"]:.0f} partly '
        f'cloudy, and {c["blue"]:.0f} clear days over a {c["years"]}-year '
        f'record.')
    if d.get("m"):
        shares = [(m[0] + m[1] + m[2]) / MONTH_DAYS[i]
                  for i, m in enumerate(d["m"])]
        gi = max(range(12), key=lambda i: shares[i])
        bi = min(range(12), key=lambda i: shares[i])
        detail_text += (
            f' Seasonally, {MONTH_NAMES[gi]} is the grayest month '
            f'({shares[gi] * 100:.0f}% of days gray) and {MONTH_NAMES[bi]} '
            f'the least gray ({shares[bi] * 100:.0f}%).')
    if d.get("y"):
        totals = [y[5] for y in d["y"]]
        detail_text += (
            f' Year to year, total gray ranged from {min(totals):.0f} days '
            f'in {1991 + totals.index(min(totals))} to {max(totals):.0f} in '
            f'{1991 + totals.index(max(totals))}.')
    clears32 = f32["q"][0] > f["total"] or f32["q"][4] < f["total"]
    clears52 = f52["q"][0] > f["total"] or f52["q"][4] < f["total"]
    epi = (
        f'Historical year-to-year standard deviation is {fc["obs"]["sd"]:.0f} '
        f'gray days. The 2032 80% interval '
        f'{"clears" if clears32 else "overlaps"} the 1991-2020 average and '
        f'the 2052 interval {"clears" if clears52 else "overlaps"} it: '
        + ("a comparatively distinct statistical signal."
           if clears32 and clears52 else
           "treat the median shift as weak signal inside wide statistical "
           "fog."))
    if r["fb"]["coverage"] < 0.90:
        epi += (f' Station coverage in 1991-2020 was '
                f'{f["coverage"] * 100:.0f}%; missing days add uncertainty '
                'beyond the plotted band.')
    bucket_names = ["Snow", "Rain", "Dry overcast", "Partly cloudy",
                    "Blue/clear"]
    bt = ['<div class="tablewrap" style="max-height:none"><table><thead><tr>'
          '<th class="city">Bucket</th><th>1991-2020</th><th>2032 median</th>'
          '<th>2052 median</th></tr></thead><tbody>']
    for i, bn in enumerate(bucket_names):
        bt.append(
            f'<tr><td class="city">{bn}</td><td>{fc["obs"]["b"][i]:.0f}</td>'
            f'<td>{f32["b"][i]:.0f} ({signed(f32["b"][i] - fc["obs"]["b"][i])})</td>'
            f'<td>{f52["b"][i]:.0f} ({signed(f52["b"][i] - fc["obs"]["b"][i])})</td></tr>')
    bt.append(
        f'<tr><td class="city"><strong>Total gray</strong></td>'
        f'<td><strong>{f["total"]:.0f}</strong></td>'
        f'<td><strong>{f32["q"][2]:.0f}</strong> [{f32["q"][0]:.0f}-'
        f'{f32["q"][4]:.0f}]</td>'
        f'<td><strong>{f52["q"][2]:.0f}</strong> [{f52["q"][0]:.0f}-'
        f'{f52["q"][4]:.0f}]</td></tr>')
    bt.append("</tbody></table></div>")
    prev_html = (f'<a href="../{prev_r["slug"]}/">&larr; Less gray: '
                 f'{prev_r["city"]}, {prev_r["state"]} '
                 f'({prev_r["fb"]["total"]:.0f})</a>' if prev_r else "")
    next_html = (f'<a href="../{next_r["slug"]}/">Grayer: '
                 f'{next_r["city"]}, {next_r["state"]} '
                 f'({next_r["fb"]["total"]:.0f}) &rarr;</a>' if next_r else "")
    city_fc = {"slug": slug, "city": r["city"], "state": r["state"],
               "obs": fc["obs"], "f2032": f32, "f2052": f52,
               "series": series[slug]}
    return (CITY_TEMPLATE
            .replace("__FAVICON__", FAVICON)
            .replace("__TOPBAR__", topbar("../../", nav=False))
            .replace("__TITLE__",
                     f"{name} gray-sky days: {f['total']:.0f} gray, "
                     f"{f['blue']:.0f} blue per year; 2032/2052 extrapolation")
            .replace("__DESC__", summary)
            .replace("__CANON__", f"{SITE}/city/{slug}/")
            .replace("__TIER__", r["tier"].capitalize())
            .replace("__POP__", f'{r["pop"]:,}')
            .replace("__STATION__", r["station"])
            .replace("__COV__", f'{f["coverage"] * 100:.0f}')
            .replace("__HEADING__", name)
            .replace("__SUMMARY__", summary)
            .replace("__DETAIL_TEXT__", detail_text)
            .replace("__COMPARE_HREF__",
                     f'../../?compare={r["city"]},{r["state"]}#compare')
            .replace("__CITY__", r["city"])
            .replace("__OBS_TOTAL__", f'{f["total"]:.0f}')
            .replace("__OBS_RANK__", str(f["overall"]))
            .replace("__OBS_SD__", f'{fc["obs"]["sd"]:.0f}')
            .replace("__F32_MED__", f'{f32["q"][2]:.0f}')
            .replace("__F32_PI__", f'{f32["q"][0]:.0f}-{f32["q"][4]:.0f}')
            .replace("__F32_SHIFT__", signed(f32["q"][2] - f["total"]))
            .replace("__F32_P__", f'{f32["p_grayer"] * 100:.0f}')
            .replace("__F32_RANK__", str(f32["rank"]))
            .replace("__F52_MED__", f'{f52["q"][2]:.0f}')
            .replace("__F52_PI__", f'{f52["q"][0]:.0f}-{f52["q"][4]:.0f}')
            .replace("__F52_SHIFT__", signed(f52["q"][2] - f["total"]))
            .replace("__F52_P__", f'{f52["p_grayer"] * 100:.0f}')
            .replace("__F52_RANK__", str(f52["rank"]))
            .replace("__EPISTEMIC__", epi)
            .replace("__BUCKET_TABLE__", "".join(bt))
            .replace("__PREV__", prev_html)
            .replace("__NEXT__", next_html)
            .replace("__CITY_JSON__",
                     json.dumps(r, separators=(",", ":")))
            .replace("__DETAIL_JSON__",
                     json.dumps(d, separators=(",", ":")))
            .replace("__FC_JSON__",
                     json.dumps(city_fc, separators=(",", ":"))))


REDIRECT_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Moved: __TITLE__</title>
<link rel="canonical" href="__CANON__">
<meta http-equiv="refresh" content="0; url=__TARGET__">
<meta name="robots" content="noindex">
</head>
<body>
<p>The Forecast Atlas merged into the main gray-sky cities site.
<a href="__TARGET__">Continue to __TITLE__</a>.</p>
<script>location.replace("__TARGET__");</script>
</body>
</html>
"""


def redirect_page(target, canon, title):
    return (REDIRECT_TEMPLATE
            .replace("__TARGET__", target)
            .replace("__CANON__", canon)
            .replace("__TITLE__", title))


def pittsburgh_fc_text():
    r = by_slug["pittsburgh-pa"]
    f32, f52 = r["fc"]["f2032"]["q"], r["fc"]["f2052"]["q"]
    return (
        f'Extrapolated forward, TimesFM puts Pittsburgh at a median of '
        f'{f32[2]:.0f} gray days in 2032 (80% PI {f32[0]:.0f}-{f32[4]:.0f}) '
        f'and {f52[2]:.0f} in 2052 (80% PI {f52[0]:.0f}-{f52[4]:.0f}) versus '
        f'{r["fb"]["total"]:.0f} observed: the interval swallows the shift, '
        f'which is the honest headline for almost every city.')


def main():
    DOCS.mkdir(exist_ok=True)
    # Shared assets, copied from scripts/site/ at build time.
    assets = DOCS / "assets"
    if assets.exists():
        shutil.rmtree(assets)
    assets.mkdir()
    for asset in ("atlas.css", "atlas-home.js", "atlas-city.js"):
        shutil.copy(REPO / "scripts/site" / asset, assets / asset)
    # Data files (homepage lazy-fetches future-series.json; the rest are
    # linked downloads / provenance).
    (DOCS / "data").mkdir(exist_ok=True)
    shutil.copy(DATA / "forecast.json", DOCS / "data/forecast.json")
    shutil.copy(DATA / "monthly-yearly.json", DOCS / "data/monthly-yearly.json")
    (DOCS / "data/future-series.json").write_text(
        json.dumps(series, separators=(",", ":")), encoding="utf-8")
    for png in ["gray-sky-all-cities.png", "gray-sky-five-bucket.png"]:
        shutil.copy(REPO / "assets" / png, DOCS / png)

    html = (INDEX_TEMPLATE
            .replace("__FAVICON__", FAVICON)
            .replace("__SITE__", SITE)
            .replace("__TOPBAR__", topbar("./", nav=True))
            .replace("__MAP_SVG__", MAP_SVG)
            .replace("__GRADIENT__", GRADIENT)
            .replace("__MODEL__", forecast["model"])
            .replace("__PITTSBURGH_FC__", pittsburgh_fc_text())
            .replace("__DATA_JSON__",
                     json.dumps(rows, separators=(",", ":"))))
    (DOCS / "index.html").write_text(html, encoding="utf-8")

    city_dir = DOCS / "city"
    if city_dir.exists():
        shutil.rmtree(city_dir)
    for i, r in enumerate(rows):  # rows are sorted least to most total gray
        page = city_page(r, rows[i - 1] if i else None,
                         rows[i + 1] if i + 1 < len(rows) else None)
        out = city_dir / r["slug"]
        out.mkdir(parents=True)
        (out / "index.html").write_text(page, encoding="utf-8")

    # Retired /future/ Forecast Atlas: redirects only, no other assets.
    future_dir = DOCS / "future"
    if future_dir.exists():
        shutil.rmtree(future_dir)
    future_dir.mkdir()
    (future_dir / "index.html").write_text(
        redirect_page("../", f"{SITE}/", "gray-sky cities"),
        encoding="utf-8")
    for r in rows:
        out = future_dir / "city" / r["slug"]
        out.mkdir(parents=True)
        (out / "index.html").write_text(
            redirect_page(f'../../../city/{r["slug"]}/#forecast',
                          f'{SITE}/city/{r["slug"]}/',
                          f'{r["city"]}, {r["state"]} forecast'),
            encoding="utf-8")

    urls = [f"{SITE}/"] + [f"{SITE}/city/{r['slug']}/" for r in rows]
    (DOCS / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"<url><loc>{u}</loc></url>\n" for u in urls)
        + "</urlset>\n", encoding="utf-8")
    (DOCS / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n",
        encoding="utf-8")
    print(f"wrote {DOCS/'index.html'} ({len(html)} bytes), {len(rows)} city "
          f"pages, {len(rows) + 1} /future/ redirects, assets, data, "
          "sitemap.xml (191 URLs), robots.txt, copied chart PNGs")


if __name__ == "__main__":
    main()
