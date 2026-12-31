# Gray-sky cities: rankings + local MCP server

How gray is it, really? This repo ranks 190 U.S. cities from least to most
gray-sky days, split into small, mid-size, and large tiers, and packages the
data as a local [Model Context Protocol](https://modelcontextprotocol.io)
server so an AI assistant can answer questions like "compare Pittsburgh and
Seattle" or "mid-size cities with lots of blue sky and almost no snow" with
fast in-memory lookups. No network, no database, no server left running:
stdio transport, read-only tools, bundled CSVs.

![Five-bucket gray-sky ranking chart](assets/gray-sky-five-bucket.png)

![CCD gray-sky ranking chart](assets/gray-sky-rankings.png)

## The two datasets

Blue-sky, partly cloudy, and overcast days partition the year by average
daylight sky cover and sum to about 365. Rain and snow do not belong in that
sum: a rainy day is usually also an overcast or partly cloudy day, so adding
all five double-counts. This repo therefore ships two accountings:

1. **Five-bucket (sums to 365).** Every day 1991-2020 is classified once, by
   priority: **snow** (snowfall at least 0.1 inch), else **rain**
   (precipitation at least 0.01 inch, snowfall below 0.1 inch), else
   **dry overcast**, else **partly cloudy**, else **blue/clear** (sky classes
   from daylight mean sky cover: blue at most 3/10, partly above 3/10 to
   7/10, overcast above 7/10). **Total gray = snow + rain + dry overcast** is
   the ranking metric. Note "dry overcast" is a constructed category: wet
   overcast days are counted as rain or snow instead.
2. **CCD two-ledger.** Sky ledger (blue/partly/overcast, sums to ~365 subject
   to rounding) from [NOAA Comparative Climatic Data](https://www.ncei.noaa.gov/products/land-based-station/comparative-climatic-data)
   published means over each station's own period of record through 2023,
   plus a precipitation ledger (rain, snow) from
   [GHCN-Daily](https://www.ncei.noaa.gov/data/daily-summaries/doc/GHCND_documentation.pdf)
   1991-2020 that overlaps the sky ledger and must not be added to it.

Why both? The CCD ledger is the official published count; the five-bucket
ledger is the only honest way to make five categories sum to 365. Pittsburgh
is the classic example of why the distinction matters: by overcast days it
trails Juneau, Seattle, and Portland, but by percent of possible sunshine it
is the darkest major U.S. metro.

## Universe and tiers

190 cities with a NOAA CCD sky-cover station mappable to a single city
(63 small, 91 mid-size, 36 large). This is not every U.S. city; CCD covers
major weather observing stations only. Tiers use city-proper population from
[Census Vintage 2025 estimates](https://www.census.gov/data/tables/time-series/demo/popest/2020s-total-cities-and-towns.html)
(July 1, 2025; Hilo and Kahului, HI are 2020 Census CDPs): small
25,000-99,999, mid-size 100,000-499,999, large 500,000+. There is no
universal official small/mid/large definition, so the cutoffs are stated,
not implied. Full exclusions and station choices are in the methodology
resource (`graysky://methodology`) and `src/gray_sky_mcp/data/methodology.md`.

## Run the MCP server

Requires Python 3.10+.

```bash
git clone https://github.com/ctrimm/gray-sky-cities.git
cd gray-sky-cities
python -m venv .venv && .venv/bin/pip install .
.venv/bin/gray-sky-mcp          # stdio; waits for an MCP client
# or, without installing:
.venv/bin/python -m gray_sky_mcp
# or with uv:
uvx --from . gray-sky-mcp
```

### MCP client config

Claude Desktop (`claude_desktop_config.json`), Cursor (`.cursor/mcp.json`),
or any stdio MCP client:

```json
{
  "mcpServers": {
    "gray-sky-cities": {
      "command": "/absolute/path/to/gray-sky-cities/.venv/bin/gray-sky-mcp"
    }
  }
}
```

With uv instead of a venv:

```json
{
  "mcpServers": {
    "gray-sky-cities": {
      "command": "uvx",
      "args": ["--from", "/absolute/path/to/gray-sky-cities", "gray-sky-mcp"]
    }
  }
}
```

## Tools

All tools are read-only (`readOnlyHint`), typed, and return structured JSON.

| Tool | What it does |
|---|---|
| `get_city(city, state=None)` | Both datasets for one city: tier, population, station, ranks, day counts, coverage flags. Ambiguous names (Portland) return all matches; unknown names return close matches. |
| `rank_cities(tier=None, dataset="five_bucket", metric="total_gray", order="least", limit=10)` | Ranked list by total_gray, overcast, blue, partly, rain, or snow. `total_gray` exists only in five_bucket; CCD gray ranking uses `overcast`. Limit capped at 50. |
| `compare_cities(cities=[...])` | Side-by-side profiles for 2-10 cities. |
| `find_cities(tier=None, min_blue_days=None, max_total_gray=None, max_snow_days=None, max_rain_days=None, limit=20)` | Filtered search on five-bucket counts, sorted least total gray first. Limit capped at 100. |
| `dataset_info()` | Universe, tiers, periods, definitions, exactness limits, source URLs. |

Also exposed: resource `graysky://methodology` (full methodology markdown)
and prompt `compare_gray_sky` (compare two cities with caveats).

## Exactness limits

- CCD sky counts are rounded integer means over differing station periods;
  1-2 day rank differences are not exact climate differences.
- Five-bucket counts are exact only under the stated priority rule,
  thresholds, daylight definition (sun above horizon, at least 4 valid
  daylight sky observations), and coverage scaling. Missing SNOW reports
  are treated as no measurable snow, which mainly affects warm stations.
- Airport stations can differ from downtown, especially near coasts, lakes,
  and mountains.
- City-proper population can misclassify how large a place feels (Long
  Beach is mid-size despite the LA metro).
- Trace precipitation is not counted; rain/snow thresholds are 0.01 inch
  precipitation and 0.1 inch snowfall.

## Rebuild the data

Build scripts are in `scripts/` for reproducibility (`build_rankings.py`,
`build_five_bucket.py`, `parse_ccd.py`, `station_map.py`, chart scripts).
They download NOAA CCD tables, GHCN-Daily station files, ISD-lite hourly
files, and Census estimates into a local `data/` cache (gitignored, hundreds
of MB) and regenerate the CSVs in `src/gray_sky_mcp/data/`. Sources:
[NOAA CCD](https://www.ncei.noaa.gov/products/land-based-station/comparative-climatic-data),
[GHCN-Daily](https://www.ncei.noaa.gov/data/daily-summaries/doc/GHCND_documentation.pdf),
[ISD-lite](https://www.ncei.noaa.gov/data/global-hourly/doc/isd-lite-format-document.pdf),
[Census Vintage 2025](https://www.census.gov/data/tables/time-series/demo/popest/2020s-total-cities-and-towns.html).

## Tests

```bash
.venv/bin/pip install -e '.[dev]'
.venv/bin/pytest
```

Covers loader integrity (190 rows, five-bucket sums to 365 within rounding,
rank monotonicity), every tool, fuzzy/ambiguous lookup, and a real MCP
stdio smoke test (initialize, tools/list, get_city Pittsburgh,
rank_cities large/least).
