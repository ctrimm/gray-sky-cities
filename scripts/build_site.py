#!/usr/bin/env python3
"""Generate docs/index.html (GitHub Pages) from the bundled CSVs.

Self-contained page: inline CSS/JS, embedded JSON data, chart PNGs copied
into docs/. Re-run after regenerating data or charts.
"""
import csv
import json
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

rows = []
for r in fb_sorted:
    key = (r["city"], r["state"])
    c = ccd_by_key[key]
    rows.append({
        "city": r["city"], "state": r["state"], "tier": r["tier"],
        "pop": int(r["pop"]),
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

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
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
img.chart{width:100%;height:auto;display:block;background:#fff;border:1px solid var(--line);border-radius:10px}
.controls{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:14px 0}
.controls input[type=search]{padding:8px 10px;border:1px solid var(--line);border-radius:8px;font-size:1rem;min-width:210px}
.seg{display:inline-flex;border:1px solid var(--line);border-radius:8px;overflow:hidden}
.seg button{border:0;background:#fff;padding:8px 12px;font-size:.95rem;cursor:pointer;color:var(--ink)}
.seg button[aria-pressed=true]{background:var(--blue);color:#fff}
.tablewrap{overflow-x:auto;background:#fff;border:1px solid var(--line);border-radius:10px}
table{border-collapse:collapse;width:100%;font-size:.92rem;white-space:nowrap}
th,td{padding:7px 10px;text-align:right;border-bottom:1px solid #edf2f6}
th{position:sticky;top:0;background:#eef4f9;cursor:pointer;user-select:none}
th:first-child,td:first-child,th:nth-child(2),td:nth-child(2){text-align:left}
tbody tr:hover{background:#f2f8fc}
.badge{display:inline-block;padding:1px 7px;border-radius:999px;background:#e3eef7;color:#205a86;font-size:.8rem}
.gray{font-weight:700}
.muted{color:var(--muted);font-size:.92rem}
a{color:#205a86}
footer{margin-top:44px;color:var(--muted);font-size:.92rem}
</style>
</head>
<body>
<main>
<h1>Gray-sky cities</h1>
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

<h2>All 190 cities, least to most total gray</h2>
<img class="chart" src="gray-sky-all-cities.png" alt="Stacked bars for all 190 cities sorted least to most total gray days, split into blue, partly cloudy, dry overcast, rain, and snow days">

<h2>Least and most gray within each size tier</h2>
<img class="chart" src="gray-sky-five-bucket.png" alt="Stacked bars showing the eight least gray and eight most gray cities in each size tier">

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
</ul>
<p>Full methodology, exactness limits, data files, build scripts, and a local MCP server
for querying the rankings live in the
<a href="https://github.com/ctrimm/gray-sky-cities">gray-sky-cities repository</a>.</p>

<footer>Built from NOAA and Census public data. Rankings are reproducible under the stated
choices, not official NOAA counts.</footer>
</main>
<script>
const DATA = __DATA_JSON__;
const COLS = {
 fb: [
  ["overall","Overall rank"],["city","City"],["tier","Tier"],["pop","Population"],
  ["snow","Snow"],["rain","Rain"],["dry","Dry overcast"],["partly","Partly"],
  ["blue","Blue"],["total","Total gray"],["tier_rank","Tier rank"],["coverage","Coverage"]],
 ccd: [
  ["overall","Overall rank"],["city","City"],["tier","Tier"],["pop","Population"],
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
  if(key==="city") return v;
  if(key==="tier") return '<span class="badge">' + v + "</span>";
  if(key==="pop") return v.toLocaleString("en-US");
  if(key==="coverage") return Math.round(v*100) + "%";
  if(key==="total" || key==="overcast") return '<span class="gray">' + Math.round(v) + "</span>";
  return Math.round(v);
}
function render(){
  const cols = COLS[state.ds];
  thead.innerHTML = "<tr>" + cols.map(c =>
    '<th data-key="' + c[0] + '">' + c[1] +
    (state.sortKey===c[0] ? (state.sortDir>0 ? " &#9650;" : " &#9660;") : "") +
    "</th>").join("") + "</tr>";
  thead.querySelectorAll("th").forEach(th => th.addEventListener("click", () => {
    const k = th.dataset.key;
    if(state.sortKey===k) state.sortDir *= -1; else {state.sortKey=k; state.sortDir=1;}
    render();
  }));
  let rows = DATA.filter(r =>
    (state.tier==="all" || r.tier===state.tier) &&
    (r.city + " " + r.state).toLowerCase().includes(state.q));
  rows.sort((a,b) => {
    const va = val(a, state.sortKey), vb = val(b, state.sortKey);
    return (typeof va === "string" ? va.localeCompare(vb) : va - vb) * state.sortDir;
  });
  tbody.innerHTML = rows.map(r =>
    "<tr>" + cols.map(c => "<td>" + fmt(r, c[0]) + "</td>").join("") + "</tr>").join("");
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

DOCS.mkdir(exist_ok=True)
html = TEMPLATE.replace("__DATA_JSON__", json.dumps(rows, separators=(",", ":")))
(DOCS / "index.html").write_text(html, encoding="utf-8")
for png in ["gray-sky-all-cities.png", "gray-sky-five-bucket.png"]:
    shutil.copy(REPO / "assets" / png, DOCS / png)
print(f"wrote {DOCS/'index.html'} ({len(html)} bytes), copied chart PNGs")
