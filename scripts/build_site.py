#!/usr/bin/env python3
"""Generate the unified GitHub Pages site in docs/.

One site, one identity: the Noctilucent Atlas dark twilight design (Neon
review, NEON_REVIEW.md) covers both the observed 1991-2020 record and the
TimesFM extrapolation to 2032/2052. This builder generates everything:

- docs/index.html - hero with uncertainty stats, map with 1991-2052 year
  scrubber (observed/extrapolated label switches at 2020, uncertainty halos
  in forecast years, Total/Shift/Uncertainty encodings), Recharts overall +
  by-tier rankings, projected-shift dumbbells, compare (bucket bars +
  trajectories with 80% bands, shareable ?compare=), sticky-header data
  table with search/sort/tier filter/CCD toggle plus 2032 and 2052 median
  [80% PI] columns, Pittsburgh callout, sources, and downloadable PNGs.
- docs/city/<slug>/index.html - observed seasonal/heatmap/replay plus a
  forecast section (id="forecast": horizon triad, fan chart, bucket
  composition shift, seasonal ribbon), prev/next by observed gray.
- docs/caveats/index.html and docs/methodology/index.html - the full
  caveats/disclaimer text and the behind-the-scenes pipeline write-up.
  Index and city pages carry only a small footer line linking to them.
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
             'stop-opacity="0.22"/><stop offset="55%" stop-color="#5cc8ff" '
             'stop-opacity="0.08"/><stop offset="100%" stop-color="#5cc8ff" '
             'stop-opacity="0"/></radialGradient>'
             '<radialGradient id="halo-2052"><stop offset="0%" stop-color="#b4a0ff" '
             'stop-opacity="0.22"/><stop offset="55%" stop-color="#b4a0ff" '
             'stop-opacity="0.08"/><stop offset="100%" stop-color="#b4a0ff" '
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
                 '<a class="realm" href="#shifting">Projected shifts</a>'
                 '<a class="realm" href="#compare">Compare</a>'
                 '<a class="realm" href="#table">Table</a></nav>')
    return f"""<header class="topbar">
<a class="brand" href="{root}">Gray-Sky Cities</a>
{links}
<span class="spacer"></span>
<span class="seg" role="group" aria-label="Forecast horizon">
<button data-horizon-btn="2032" aria-pressed="true">2032</button>
<button data-horizon-btn="2052" aria-pressed="false">2052</button>
</span>
<button class="theme-toggle" type="button" aria-pressed="false">Dark</button>
</header>"""


def doc_topbar(active):
    """Header for the text pages: no horizon toggle, links to both pages."""
    def link(slug, label):
        cls = "realm active" if slug == active else "realm"
        return f'<a class="{cls}" href="../{slug}/">{label}</a>'
    return f"""<header class="topbar">
<a class="brand" href="../">Gray-Sky Cities</a>
<nav aria-label="About this site">
{link("methodology", "Methodology")}
{link("caveats", "Caveats")}
</nav>
<span class="spacer"></span>
<button class="theme-toggle" type="button" aria-pressed="false">Dark</button>
</header>"""


def page_footer(root):
    return (f'<footer>Built from NOAA and Census public data. '
            f'<a href="{root}caveats/">Caveats and disclaimer</a> · '
            f'<a href="{root}methodology/">Methodology</a></footer>')


INDEX_TEMPLATE = """<!DOCTYPE html>
<html lang="en" data-horizon="2032">
<head>
<meta charset="utf-8">
__FAVICON__
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Gray-sky cities: 190 U.S. cities ranked least to most gray, observed 1991-2020 and extrapolated to 2032 and 2052</title>
<meta name="description" content="190 U.S. cities ranked by gray-sky days (snow, rain, dry overcast, partly cloudy, blue; summing to 365) from NOAA station records 1991-2020, with TimesFM extrapolation to 2032 and 2052 and 80% prediction intervals.">
<link rel="canonical" href="__SITE__/">
<script src="assets/theme.js"></script>
<link rel="stylesheet" href="assets/atlas.css">
</head>
<body>
__TOPBAR__
<main>
<section class="hero">
<div>
<p class="eyebrow">Gray-sky cities · 190 NOAA stations · observed 1991-2020, extrapolated to 2052</p>
<h1>How gray is it, and how gray could it get?</h1>
<p class="subhead">190 U.S. cities ranked from least to most gray. Every day
of the year falls in one of five buckets: <strong>snow, rain, dry overcast,
partly cloudy, or blue/clear</strong>. The buckets sum to 365, and total gray
is snow + rain + dry overcast. The 2032 and 2052 figures come from Google's
TimesFM model extrapolating each city's 1991-2020 station record, shown as
medians with 80% prediction intervals.</p>
<div class="telemetry">
<div class="stat"><div class="v" id="stat-shift">-</div>
<div class="k">Median city shift, <span class="horizon-year">2032</span> vs 1991-2020</div></div>
<div class="stat"><div class="v" id="stat-clear">-</div>
<div class="k">Cities whose 80% interval clears their average</div></div>
<div class="stat"><div class="v" id="stat-width">-</div>
<div class="k">Median 80% interval half-width</div></div>
</div>
</div>

</section>

<p>Rainy and snowy days are usually cloudy too, so the five buckets sum to
365 only under a priority rule applied to daily records from 1991-2020: a day
with measurable snow counts as snow, otherwise a day with measurable rain
counts as rain, otherwise the day is classified by its average daylight sky
cover (overcast, partly cloudy, or blue). Cities are grouped by city-proper
population: small 25,000-99,999 (63 cities), mid-size 100,000-499,999 (91),
large 500,000+ (36). Yuma, Arizona is the least gray city overall at 48 gray
days a year. Hilo, Hawaii is the grayest at 292, almost all rain.</p>
<p class="micro">The 190 cities are the ones with a NOAA sky-cover station
record, mostly at airports. See <a href="caveats/">caveats and disclaimer</a>
and <a href="methodology/">methodology</a>.</p>

<h2 id="map">The map, 1991 to 2052</h2>
<p>Each dot is a city, colored by total gray days and sized by tier (small,
mid-size, large). Scrub or play through the years: the label switches from
observed to extrapolated at 2020, and after 2020 each dot gets a halo sized
by its 80% prediction interval. The encoding switch shows total gray, shift
versus the 1991-2020 average (muted dots have intervals crossing that
average), or interval width. Hover or tap a dot for its numbers; click to
open the city page.</p>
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
<span><i class="sw" style="background:var(--bucket-blue)"></i>Blue/clear</span>
<span><i class="sw" style="background:var(--bucket-partly)"></i>Partly cloudy</span>
<span><i class="sw" style="background:var(--bucket-dry)"></i>Dry overcast</span>
<span><i class="sw" style="background:var(--bucket-rain)"></i>Rain</span>
<span><i class="sw" style="background:var(--bucket-snow)"></i>Snow</span>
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

<h2 id="shifting">Biggest projected shifts</h2>
<p>Largest projected shifts in <span class="horizon-year">2032</span>,
ranked by median shift versus the 1991-2020 average. The bar is the 80%
interval, the bright core the 50% interval, the dot the median. A hollow dot
means the interval crosses zero. Toggle 2032/2052 in the top bar.</p>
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
<p>Pick up to four cities to compare their observed five-bucket bars,
1991-2052 trajectories with 80% bands, and a side-by-side table. The
selection is stored in the URL, so comparison links can be shared. The +
button in the table below also adds a city.</p>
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
<p class="micro">Past 2020 the lines are TimesFM extrapolation with 80%
bands. See the <a href="caveats/">caveats page</a>.</p>

<h2 id="table">Explore the data</h2>
<p>Two observed datasets: the <strong>five-bucket</strong> classification
above, which sums to 365, and the <strong>NOAA CCD ledger</strong>, where blue
+ partly + overcast sum to about 365 and rain and snow overlap those
categories. The last two columns are the TimesFM extrapolation, median total
gray with its 80% interval, muted when the interval crosses the 1991-2020
average. Click a column header to sort.</p>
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
<p>Pittsburgh averages 203 cloudy days in the NOAA table, behind Juneau
(280), Seattle (226), Portland (222), Buffalo (208), and others. The
reputation comes from sunshine: about 42% of possible sunshine and roughly
2,021 sunshine hours a year, the fewest of any major U.S. metro in NOAA-based
rankings, with only 59 clear days. In the five-bucket accounting Pittsburgh
has 36 blue days and 240 total gray days, fourth-grayest among mid-size
cities behind Syracuse, Anchorage, and Rochester. Seattle and Portland have
more fully overcast days; Pittsburgh's partly cloudy days are darker, and its
winters get very little sun.</p>
<p>__PITTSBURGH_FC__ <a href="city/pittsburgh-pa/#forecast">Pittsburgh's
forecast section</a> shows the full fan.</p>
</div>

<h2 id="sources">Sources and method</h2>
<ul>
<li>Sky ledger and station universe: <a href="https://www.ncei.noaa.gov/products/land-based-station/comparative-climatic-data">NOAA/NCEI Comparative Climatic Data</a> (clear 0-3/10, partly 4-7/10, cloudy 8-10/10 average daylight sky cover; station period of record through 2023).</li>
<li>Hourly sky observations 1991-2020: NOAA Integrated Surface Database, <a href="https://www.ncei.noaa.gov/data/global-hourly/doc/isd-lite-format-document.pdf">ISD-lite format documentation</a> (ISD-lite 1991-2012, full ISD cloud layers 2013-2020).</li>
<li>Daily rain and snow: <a href="https://www.ncei.noaa.gov/data/daily-summaries/doc/GHCND_documentation.pdf">NOAA GHCN-Daily documentation</a> (rain at least 0.01 in with no measurable snow; snow at least 0.1 in).</li>
<li>Population tiers: <a href="https://www.census.gov/data/tables/time-series/demo/popest/2020s-total-cities-and-towns.html">Census Vintage 2025 incorporated-place estimates</a>, July 1, 2025 (Hilo and Kahului use 2020 Census CDP populations).</li>
<li>Map outlines: <a href="https://github.com/topojson/us-atlas">us-atlas</a> state boundaries derived from U.S. Census Bureau TIGER cartographic boundary files, Albers projection with Alaska and Hawaii insets.</li>
</ul>
<p><strong>Forecast model:</strong> __MODEL__. For each city the inputs are
the 1991-2020 yearly five-bucket and total-gray series (30 points) and the
monthly total-gray series (360 points). The outputs are quantile forecasts
for 2021-2052. Bucket composition is anchored to the total-gray median and
renormalized to sum to 365; seasonal shape comes from the monthly model.</p>
<p>The <a href="methodology/">methodology page</a> covers how the data was
sourced, extracted, transformed, forecast, and deployed. The
<a href="https://github.com/ctrimm/gray-sky-cities">repository</a> has
the data files
(<a href="data/forecast.json">forecast.json</a>,
<a href="data/future-series.json">future-series.json</a>,
<a href="data/monthly-yearly.json">monthly-yearly.json</a>), build scripts, a
local MCP server for querying the rankings, and the
<a href="https://github.com/ctrimm/gray-sky-cities/blob/main/NEON_REVIEW.md">design
review</a> behind this site.</p>

<h2>Downloadable charts</h2>
<p class="muted">Static versions of the observed rankings, for slides and print.</p>
<p><a href="gray-sky-all-cities.png" download>Download the all-cities chart (PNG)</a></p>
<a href="gray-sky-all-cities.png"><img class="chart" src="gray-sky-all-cities.png" alt="Stacked bars for all 190 cities sorted least to most total gray days, split into blue, partly cloudy, dry overcast, rain, and snow days"></a>
<p><a href="gray-sky-five-bucket.png" download>Download the by-tier chart (PNG)</a></p>
<a href="gray-sky-five-bucket.png"><img class="chart" src="gray-sky-five-bucket.png" alt="Stacked bars showing the eight least gray and eight most gray cities in each size tier"></a>

__FOOTER__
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
<script src="../../assets/theme.js"></script>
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
<h2>2032 and 2052 extrapolation</h2>
<p class="micro">TimesFM extrapolation of the 1991-2020 station record.
Medians with 80% prediction intervals; an interval crossing the 1991-2020
average means the shift is not statistically distinct. See the
<a href="../../caveats/">caveats page</a>.</p>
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
<p>Solid line: observed yearly total gray. Dashed line and bands: TimesFM
median with 50% and 80% prediction intervals. The amber line at 2020 is
where observation ends.</p>
<div class="chartbox"><div id="fan-chart"><p class="muted" style="padding:12px">Loading trajectory...</p></div></div>

<h3>Five-bucket composition shift</h3>
<p>Observed bucket counts next to extrapolated medians, gray buckets on the
left. White whiskers mark the 80% interval for total gray; the dashed line
is the 1991-2020 average.</p>
<div class="chartbox"><div id="bucket-chart"></div></div>
__BUCKET_TABLE__

<h3>Seasonal shift, <span class="horizon-year">2032</span></h3>
<p>Gray share of days by month: observed curve and extrapolated median with
an 80% band, from the monthly TimesFM model. Toggle 2032/2052 in the top
bar.</p>
<div class="chartbox"><div id="seasonal-chart"></div></div>
<div id="seasonal-strip" style="display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:6px"></div>
<p class="micro">Monthly shift in gray-share percentage points versus 1991-2020.</p>
</section>

<nav class="prevnext" aria-label="Neighboring cities by total gray">
<span>__PREV__</span><span>__NEXT__</span>
</nav>
__FOOTER__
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
        f'in 2052 (80% PI {f52["q"][0]:.0f}-{f52["q"][4]:.0f}).')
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
        f'Year-to-year standard deviation in 1991-2020 was '
        f'{fc["obs"]["sd"]:.0f} gray days. The 2032 80% interval '
        f'{"does not include" if clears32 else "includes"} the 1991-2020 '
        f'average, and the 2052 interval '
        f'{"does not include" if clears52 else "includes"} it'
        + ("."
           if clears32 and clears52 else
           ", so the median shift is small next to the interval width."))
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
            .replace("__FOOTER__", page_footer("../../"))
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


DOC_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
__FAVICON__
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<meta name="description" content="__DESC__">
<link rel="canonical" href="__CANON__">
<script src="../assets/theme.js"></script>
<link rel="stylesheet" href="../assets/atlas.css">
</head>
<body>
__TOPBAR__
<main>
<article class="doc">
__BODY__
</article>
__FOOTER__
</main>
</body>
</html>
"""


CAVEATS_BODY = """<a class="backlink" href="../">&larr; All 190 cities</a>
<p class="eyebrow">Gray-sky cities</p>
<h1>Caveats and disclaimer</h1>
<p class="subhead">What the numbers on this site can and cannot support.
The <a href="../methodology/">methodology page</a> covers how the data was
sourced and processed.</p>

<h2>Which cities are included</h2>
<p>The 190 cities are the ones with a NOAA Comparative Climatic Data (CCD)
sky-cover station record that maps to a single city. CCD covers major
weather observing stations. It does not cover every U.S. city, and there is
no official sky-cover day count for every place. A city missing from the
ranking has no suitable station record in that table. That says nothing
about its weather.</p>
<p>Multi-city stations (Midland-Odessa, Greenville-Spartanburg, and similar)
were excluded because assigning one city's population to a shared station
would be arbitrary. Three shared stations were assigned to one city and are
labeled by station name in the data: Dallas-Fort Worth counts as Dallas,
Greater Cincinnati Airport as Cincinnati, and Minneapolis-St. Paul as
Minneapolis.</p>

<h2>Stations sit at airports</h2>
<p>Most stations are at airports. Airport conditions can differ from
downtown, especially near coasts, lakes, and mountains, where a few miles
changes cloud cover. Treat each number as the station's climate assigned to
the city name, because that is what it is.</p>

<h2>Sky cover: ceilometers and human observers disagree</h2>
<p>Sky cover for 1991-2020 comes mostly from ASOS ceilometers, which detect
clouds below about 12,000 feet. The older NOAA CCD table came from human
observers who saw the whole sky, including high cirrus. Blue days in the
five-bucket data therefore run higher than clear days in the NOAA table,
especially in the interior West.</p>
<p>Tucson shows 275 blue days in the
five-bucket data and 193 clear days in the NOAA table. Phoenix shows 157
blue against 211 clear in the other direction on the partly cloudy split.
Total gray is steadier across the two methods than the blue/partly split.
Rank gaps of a day or two between neighboring cities are noise.</p>

<h2>The 365-day sum is constructed</h2>
<p>Snow, rain, dry overcast, partly cloudy, and blue days sum to 365
because of a priority rule: snow first, then rain, then sky class. Wet
overcast days count as rain or snow, so "dry overcast" is a constructed
category. These counts are reproducible from the build scripts. They are
not official NOAA counts, and NOAA does not publish a five-category version
of this table.</p>
<p>Thresholds matter at the margin. A snow day needs at least 0.1 inch of
snowfall and a rain day at least 0.01 inch of precipitation with snowfall
under 0.1 inch. Trace precipitation counts as neither. A day with 0.09 inch
of snow and measurable precipitation counts as rain.</p>

<h2>Population tiers use city-proper population</h2>
<p>Small (25,000-99,999), mid-size (100,000-499,999), and large (500,000+)
come from Census city-proper estimates. There is no official definition of
these tiers; the cutoffs are stated so the grouping can be checked. A large
metro suburb can land in the small or mid-size tier (Long Beach is mid-size
inside the Los Angeles metro), and a consolidated city-county can look
larger than its urban core feels.</p>

<h2>Missing data and coverage</h2>
<p>Counts are scaled to a 365-day year by the days that could be
classified. Median coverage is 98.4% of days in 1991-2020. The lowest is
Denver at 81.0%, then Yuma at 86.7%. No city is under 80%. Where a station
record ends or gaps, a successor station fills in; every use is flagged in
the data file. Seven single station-years are missing entirely: Williston
2020, Helena 2014, Lewiston 2011, Columbia, Missouri 2014, Denver 2013,
Fort Myers 1997, and Austin 2000. Those years are filled with the city's
average pattern at 0% coverage in the yearly series.</p>
<p>Missing snowfall reports count as no measurable snow. That mainly
affects warm stations where snowfall reporting lapses for years. At some
northern stations it undercounts snow by up to about 10 days a year, with
those days landing in rain instead.</p>

<h2>The NOAA CCD ledger has its own limits</h2>
<p>The CCD blue/partly/overcast counts are rounded integer means over each
station's own period of record through 2023. Stations average over
different years, so the ledger mixes periods. Rain and snow in that ledger
come from a different source and period (GHCN-Daily, 1991-2020) and overlap
the sky categories. Adding all five CCD-ledger numbers double-counts days.</p>

<h2>Forecast disclaimer</h2>
<p>Everything past 2020 is statistical extrapolation. Google's TimesFM
model projects each city's 1991-2020 station series forward as a numerical
sequence. It has no physics, no emissions scenarios, and no ocean or
warming feedback. It cannot know about climate change, land-use change
around an airport, or a station move.</p>
<p>Thirty annual observations is a short baseline for noisy weather. The
switch from human observers to ASOS ceilometers during the record also
shifts the series being extrapolated. The intervals show the result: the
median 80% interval is about 69 days wide in 2032 and 86 days wide in
2052, and no city's 80% interval clears its 1991-2020 average at either
horizon. Read the 2032 and 2052 figures as ranges. The median is the middle
of a wide range, and small median shifts carry little information.</p>

<h2>How to read the intervals</h2>
<p>An 80% prediction interval is the range the model assigns 80%
probability to. One year in five should land outside it even if the model
is well calibrated. Hollow dots and muted numbers mean the interval crosses
the 1991-2020 average, so the direction of the shift is not statistically
distinct from no change. That applies to every city on this site at both
horizons.</p>

<p>See also: <a href="../methodology/">methodology</a> and the
<a href="../">full ranking</a>.</p>
"""


METHODOLOGY_BODY = """<a class="backlink" href="../">&larr; All 190 cities</a>
<p class="eyebrow">Gray-sky cities</p>
<h1>Methodology</h1>
<p class="subhead">How the data was sourced, extracted, transformed,
forecast, and turned into this site. Limits of the numbers are on the
<a href="../caveats/">caveats page</a>.</p>

<h2>The question</h2>
<p>Pittsburgh is often called America's cloudiest city. Checking that claim
needs a definition of cloudy and a count for every comparable city.
Pittsburgh averages 203 cloudy days in NOAA's table, behind Juneau (280),
Seattle (226), and Portland (222). Its reputation comes from sunshine:
about 42% of possible sunshine and roughly 2,021 sunshine hours a year, the
fewest of any major U.S. metro in NOAA-based rankings. This site ranks 190
cities by gray days so claims like that can be checked against a stated
definition.</p>

<h2>The accounting problem</h2>
<p>Blue, partly cloudy, and overcast days partition the year by average
daylight sky cover and sum to about 365. Rain and snow do not fit that sum.
A rainy day is usually also overcast, and a day can have both rain and
snow, so clear + partly + cloudy + rain + snow double-counts days. NOAA's
own notes warn that precipitation-day frequency should not be read as
cloudy-day frequency.</p>
<p>The site ships two accountings. The NOAA CCD ledger keeps the official
published sky counts and puts rain and snow in a separate overlapping
ledger. The five-bucket version forces five categories to sum to 365 with a
priority rule on daily records: snow, then rain, then dry overcast, partly
cloudy, blue. Total gray (snow + rain + dry overcast) is the ranking
metric.</p>

<h2>Sources</h2>
<ul>
<li><a href="https://www.ncei.noaa.gov/products/land-based-station/comparative-climatic-data">NOAA/NCEI Comparative Climatic Data</a>:
the cloudiness table <code>clpcdy23.txt</code> (mean clear, partly cloudy,
and cloudy days per station, through 2023) defines the station universe and
the CCD ledger. Clear is 0-3/10 average daylight sky cover, partly 4-7/10,
cloudy 8-10/10.</li>
<li>NOAA Integrated Surface Database (ISD) hourly observations, 1991-2020:
sky cover for the five-bucket classification. Format references:
<a href="https://www.ncei.noaa.gov/data/global-hourly/doc/isd-lite-format-document.pdf">ISD-lite documentation</a>
and the full ISD format for cloud layers.</li>
<li><a href="https://www.ncei.noaa.gov/data/daily-summaries/doc/GHCND_documentation.pdf">NOAA GHCN-Daily</a>:
daily precipitation (<code>PRCP</code>) and snowfall (<code>SNOW</code>) per
station.</li>
<li><a href="https://www.census.gov/data/tables/time-series/demo/popest/2020s-total-cities-and-towns.html">Census Vintage 2025</a>
incorporated-place population estimates (July 1, 2025) for size tiers. Hilo
and Kahului, Hawaii use 2020 Census CDP populations because Hawaii has no
incorporated places in that file.</li>
<li><a href="https://github.com/topojson/us-atlas">us-atlas</a> state
boundaries, derived from Census Bureau TIGER cartographic boundary files,
for the map.</li>
<li><a href="https://github.com/google-research/timesfm">Google TimesFM</a>
2.5 200M for the 2032/2052 extrapolation, covered below.</li>
</ul>

<h2>Extract: building the 190-city universe</h2>
<p>The CCD cloudiness table starts with 270 station rows. Excluded:
Puerto Rico and Pacific stations, stations that are not a single city
(Mount Washington, Quillayute, Cape Hatteras, Block Island, and similar),
multi-city stations where one city's population would be arbitrary
(Midland-Odessa, Greenville-Spartanburg, Bristol/Johnson City/Kingsport,
Greensboro/Winston-Salem/High Point), duplicate stations for the same city,
and places under 25,000 population. That leaves 190 cities: 63 small
(25,000-99,999), 91 mid-size (100,000-499,999), 36 large (500,000+).</p>
<p>One station per city. Where duplicates existed, the longer-record
airport station stayed: Seattle-Tacoma over downtown Seattle, LaGuardia
over JFK and Central Park, Washington National over Dulles, and similar.
Consolidated governments (Louisville/Jefferson County, Nashville-Davidson,
Lexington-Fayette, and others) were matched to their Census place records
by hand.</p>
<p>Downloads land in a local cache that stays out of git: the CCD table,
one GHCN-Daily fixed-width file per station, ISD hourly files per
station-year (about 5,700 files for 190 cities over 30 years), and the
Census estimates file.</p>
<p>The cache runs to hundreds of megabytes. The repo ships the derived
CSVs and JSON instead.</p>

<h2>Transform: classifying every day, 1991-2020</h2>
<p>Each city gets one bucket per day for 30 years, February 29 excluded.
The priority rule:</p>
<ul>
<li><strong>Snow</strong>: snowfall at least 0.1 inch
(<code>SNOW</code> at least 3 mm in GHCN units).</li>
<li><strong>Rain</strong>: precipitation at least 0.01 inch
(<code>PRCP</code> at least 3 tenths of a millimeter) with snowfall under
0.1 inch.</li>
<li><strong>Dry overcast / partly cloudy / blue</strong>: no qualifying
precipitation, classified by mean daylight sky cover. Blue is at most
3/10, partly above 3/10 to 7/10, overcast above 7/10.</li>
</ul>
<p>Sky cover needs hourly observations reduced to a daily daylight mean.
Local dates come from station latitude and longitude (timezonefinder plus
zoneinfo). An observation counts as daylight when the sun is above the
horizon at that time (astral). A day needs at least 4 valid daylight sky
observations to classify. Obscured and missing codes are invalid.</p>
<p>The sky source is a hybrid. ISD-lite sky codes collapse after 2012:
Seattle's missing fraction goes from 0.3% in 2012 to 34% in 2013 and 57%
in 2020.</p>
<p>So 1991-2012 uses ISD-lite hourly sky codes and 2013-2020 uses
full-format ISD cloud layers (the maximum layer coverage, with clear-sky
reports as clear). Sky codes map to tenths at category midpoints rather
than nominal oktas. In the ASOS era the broken-cloud code covers 5-7
oktas; treating it as a literal 7 oktas made Seattle and Pittsburgh far
grayer than their NOAA values in prototype tests.</p>
<p>Missing data rules: a missing snowfall report counts as no measurable
snow, and a missing precipitation report makes the day unclassified.
Counts scale to a 365-day year by classified days.</p>
<p>Median coverage is 98.4% of days; Denver is lowest at 81.0%. Where a
station record ends or
gaps, successor station codes from ISD history fill in, including the
1998-2004 renumbering gap. Manual overrides cover Yuma (successor Marine
Corps Air Station record), Denver (Stapleton for pre-DIA years), Eureka
(sky from Arcata Airport), and Oak Ridge (sky from Knoxville). Every
successor use is flagged in the CSV.</p>
<p>The same daily classification aggregates into monthly averages, yearly
series, and a month-by-year gray grid per city. Monthly buckets sum to the
length of the month and yearly buckets to 365.</p>

<h2>Validation</h2>
<ul>
<li>Bucket sums run 364.9-365.1 for all 190 cities, and tier ranks are
monotonic in total gray.</li>
<li>Five-bucket rain and snow track the earlier GHCN-only counts: median
difference +0.5 days for rain, 0.0 for snow.</li>
<li>Sky-only marginals differ from the NOAA table in the expected
direction: median overcast 39 days lower, blue 24 days higher, because
ceilometers miss high cloud that human observers recorded. Seattle's sky
split here is 45 blue / 87 partly / 233 overcast against NOAA's 58 / 82 /
226. Juneau matches closely at 36 / 48 / 280 against 44 / 41 / 280.</li>
<li>Yearly series means reconcile with the published annual rows: median
difference 0.3 days, worst about 9 days at a sparse-coverage city, because
yearly rows weight each year equally while the annual row weights
classified days.</li>
</ul>

<h2>Load: what the site and tools read</h2>
<p>Derived data ships in the repo under
<code>src/gray_sky_mcp/data/</code>: two CSVs (five-bucket and CCD ledger),
<code>monthly-yearly.json</code> (about 615 KB, fetched only when a city
detail opens), and <code>forecast.json</code>. The homepage also fetches a
generated year-by-year series file for the map scrubber and compare
trajectories. City pages embed only their own data slice and fetch
nothing.</p>
<p>The same files back a local MCP server (Python, FastMCP, stdio
transport, no network, no standing server). Tools:
<code>get_city</code>, <code>rank_cities</code>,
<code>compare_cities</code>, <code>find_cities</code>, and
<code>dataset_info</code>, plus a methodology resource. Run it with
<code>gray-sky-mcp</code> after <code>pip install .</code> in a clone of
the repo.</p>

<h2>Forecasting with TimesFM</h2>
<p>TimesFM is Google's time-series foundation model: a model pretrained on
large collections of time series that forecasts a new series from its
history alone, with quantile outputs for uncertainty. That fits this
dataset, where 190 short series need forecasts with intervals and there is
no training set of city gray-day histories to fit a bespoke model on. The
checkpoint is <code>google/timesfm-2.5-200m-pytorch</code> (TimesFM 2.5,
200M parameters, PyTorch), run on CPU.</p>
<p>Inputs per city: the yearly five-bucket series and yearly total-gray
series (30 points each, 1991-2020) and the monthly total-gray series (360
points). The model forecasts 2021-2052.</p>
<p>Total-gray quantiles (p10, p25, p50, p75, p90) form the trajectory and
intervals, clamped to 0-365. Bucket
composition at 2032 and 2052 comes from the bucket forecasts, anchored so
the gray buckets sum to the total-gray median and all five buckets sum to
365. Seasonal shape at the horizons comes from the monthly model, whose
annual sums cross-check the yearly model within a few days. The
probability of a grayer year than the historical average is interpolated
from the quantiles.</p>
<p>The result is mostly a measurement of uncertainty. Median 80% interval
width is 69 days in 2032 and 86 days in 2052. No city's interval clears its
1991-2020 average at either horizon.</p>
<p>Pittsburgh goes from 240 observed
gray days to a 2032 median of 242 with an interval of 221-263. The site
renders intervals wherever a forecast number appears and mutes marks whose
interval crosses the historical average.</p>

<h2>Building and deploying the site</h2>
<p>A Python generator (<code>scripts/build_site.py</code>) writes the whole
site into <code>docs/</code>: the homepage, one static page per city under
<code>city/&lt;slug&gt;/</code>, these two text pages, redirect pages for
the retired <code>/future/</code> URLs, a sitemap, and robots.txt. Static
directory pages give clean subroutes on GitHub Pages with no routing
script. Pages deploys from the <code>main</code> branch <code>/docs</code>
folder. There are no GitHub Actions workflows.</p>
<p>Charts use Recharts with React, vendored into the repo as local files.
No CDN is loaded at runtime. One ordering detail matters: the Recharts
UMD build needs prop-types loaded before React, and fails silently
otherwise.</p>
<p>The US map is an SVG pre-rendered at build time: the generator
decodes the us-atlas topojson, applies an Albers projection with Alaska
and Hawaii insets in Python, and emits state paths and city dots, so the
browser needs no mapping library.</p>
<p>The dark design came from a review by Neon (Antigravity CLI on a Mac
Studio), saved in the repo as <code>NEON_REVIEW.md</code>. The forecast
views started as a separate <code>/future/</code> site and were merged into
the main site, with redirects keeping old links working. Page copy went
through a plain-language edit pass, and the full disclaimer moved to the
<a href="../caveats/">caveats page</a> so the homepage carries one small
footer link instead.</p>

<h2>Reproduce it</h2>
<p>Everything is in the
<a href="https://github.com/ctrimm/gray-sky-cities">repository</a>:</p>
<pre><code>git clone https://github.com/ctrimm/gray-sky-cities.git
cd gray-sky-cities
python -m venv .venv &amp;&amp; .venv/bin/pip install .
.venv/bin/gray-sky-mcp        # local MCP server, stdio
.venv/bin/python scripts/build_site.py   # regenerate docs/</code></pre>
<p>Data rebuild scripts sit alongside the site builder:
<code>build_rankings.py</code> (CCD ledger), <code>build_five_bucket.py</code>
(daily classification), <code>build_monthly_yearly.py</code> (seasonal
aggregation), and <code>forecast_timesfm.py</code> (needs the
<code>timesfm</code> package, torch, and the checkpoint). They download
source files into a local cache on first run.</p>

<p>See also: <a href="../caveats/">caveats and disclaimer</a> and the
<a href="../">full ranking</a>.</p>
"""


def doc_page(slug, title, desc, body):
    return (DOC_TEMPLATE
            .replace("__FAVICON__", FAVICON)
            .replace("__TOPBAR__", doc_topbar(slug))
            .replace("__TITLE__", title)
            .replace("__DESC__", desc)
            .replace("__CANON__", f"{SITE}/{slug}/")
            .replace("__BODY__", body)
            .replace("__FOOTER__", page_footer("../")))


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
<p>This page moved into the main gray-sky cities site.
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
        f'{r["fb"]["total"]:.0f} observed. Both intervals include the '
        f'historical average, as they do for every city on this page.')


def main():
    DOCS.mkdir(exist_ok=True)
    # Shared assets, copied from scripts/site/ at build time.
    assets = DOCS / "assets"
    if assets.exists():
        shutil.rmtree(assets)
    assets.mkdir()
    for asset in ("atlas.css", "atlas-home.js", "atlas-city.js", "theme.js"):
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
            .replace("__FOOTER__", page_footer("./"))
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

    for slug, title, desc, body in (
            ("caveats", "Caveats and disclaimer - gray-sky cities",
             "Limits of the gray-sky city rankings: station universe, "
             "airport stations, ceilometer sky cover, the constructed "
             "365-day sum, coverage, and the TimesFM forecast disclaimer.",
             CAVEATS_BODY),
            ("methodology", "Methodology - gray-sky cities",
             "How the gray-sky rankings were built: NOAA CCD, ISD, and "
             "GHCN-Daily sources, daily five-bucket classification, "
             "TimesFM 2032/2052 extrapolation, and the static site build.",
             METHODOLOGY_BODY)):
        out = DOCS / slug
        out.mkdir(exist_ok=True)
        (out / "index.html").write_text(
            doc_page(slug, title, desc, body), encoding="utf-8")

    urls = [f"{SITE}/", f"{SITE}/caveats/", f"{SITE}/methodology/"] + [f"{SITE}/city/{r['slug']}/" for r in rows]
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
          "caveats + methodology pages, sitemap.xml (193 URLs), "
          "robots.txt, copied chart PNGs")


if __name__ == "__main__":
    main()
