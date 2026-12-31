# Decision log

## 2026-12-31: Two ledgers plus a five-bucket classification, not one forced sum

Blue/partly/overcast partition days by sky cover; rain and snow overlap
those categories. Adding all five double-counts and exceeds 365, and NOAA
CCD notes warn precipitation-day frequency is not cloudy-day frequency.
Decision: ship both accountings. CCD two-ledger (official published sky
means plus GHCN rain/snow overlay) and a constructed five-bucket daily
classification with priority snow > rain > dry overcast > partly > blue
that sums to 365. Ranking metric for five-bucket is total_gray
(snow + rain + dry overcast) so rainy/snowy cities do not look less gray
merely because wet days left the overcast bucket.

## 2026-12-31: Universe is CCD-station cities, not every U.S. city

No official sky-cover day count exists for every incorporated place.
Official station observations cover the 190-city CCD universe after
exclusions (non-city stations, multi-city stations, duplicates, places
under 25,000, Puerto Rico/Pacific). Gridded reanalysis for every place was
rejected for the headline ranking: modeled grid cells are not exact city
observations.

## 2026-12-31: Tier cutoffs stated, city-proper population

Small 25,000-99,999, mid 100,000-499,999, large 500,000+, Census Vintage
2025 July 1, 2025 incorporated-place estimates (Hilo/Kahului CDPs from 2020
Census). No universal official definition exists; metro population was
rejected because station-to-city mapping is city-level, at the cost of
known oddities (Long Beach mid-size).

## 2026-12-31: Periods differ by ledger, on purpose

CCD sky means are over each station's own period of record through 2023
(published table; cloud_record_years shipped per city). Rain/snow and the
five-bucket classification use a common 1991-2020 window, February 29
excluded, scaled to 365 days by valid-day coverage.

## 2026-12-31: MCP server is stdio-only, bundled CSV, in-memory

User asked for quick efficient local lookups, no server left running.
Decision: Python FastMCP over stdio, CSVs bundled as package data and
parsed once at startup, pure in-memory lookups, no network, no database
(190 rows do not justify SQLite), all tools read-only with capped limits.
Raw download caches (hundreds of MB) stay out of git; build scripts are
committed for reproducibility.

## 2026-12-31: Overall chart sorted across tiers, tier tagged per row

The by-tier chart hides cross-tier comparisons (Yuma mid-size is least gray
overall; Hilo small is grayest). Decision: add an all-190 chart sorted
least-to-most total_gray overall with [S]/[M]/[L] tags and overall rank,
same colors/footnote as the five-bucket chart. Consolidated-government
place names are shortened in chart labels only; CSVs keep Census names.

## 2026-12-31: GitHub Pages from main:/docs, no Actions

Site is a single self-contained docs/index.html (inline CSS/JS, embedded
JSON generated from the bundled CSVs by scripts/build_site.py, chart PNGs
copied into docs/). Pages deploys from the main branch /docs folder rather
than GitHub Actions, keeping Actions spend at zero. Privacy: Pages sites
are publicly accessible even when the repo is private (absent Enterprise
access controls), and private-repo Pages may require a paid plan. Cory
approved a public site on 2026-12-31 and authorized flipping the repo to
public only if private-repo Pages is blocked by plan. Tree was checked
before any flip: NOAA/Census data and our code only, no secrets, no raw
caches, no personal data.

## 2026-12-31: Site rework - Recharts, map, compare, city detail

User feedback: charts in Recharts, sticky table header, PNGs moved to the
bottom, better mobile (table was too narrow to show data), maybe a US map,
easier city comparison, and click-a-city seasonal detail with heatmap and
year-by-year replay at multiple speeds.

Decisions:
- Recharts 2.12.7 UMD with React 18.3.1, vendored into docs/vendor/ (no
  CDN; prop-types must load before React or Recharts silently fails).
  Overall 190-city chart scrolls inside its container; by-tier chart is a
  tier toggle showing least 8 + most 8.
- US map is a real Albers outline (us-atlas states-10m, Census TIGER)
  pre-rendered to SVG at build time in build_site.py with Alaska/Hawaii
  insets, so the page ships no geo libraries. Dots colored by total_gray,
  sized by tier, hover/tap tooltip, click opens city detail.
- Compare: up to 4 cities, chips, stacked bars + table with least/most
  gray highlighted, state in ?compare= URL param, default Pittsburgh vs
  Seattle vs Phoenix, + button per table row.
- City detail: ?city= param, seasonal stacked bars + gray-share line,
  month x year heatmap, replay (play/pause, 0.5x-4x, scrub slider) of the
  year's buckets vs the 30-year average plus yearly total_gray line.
  Monthly/yearly data from scripts/build_monthly_yearly.py reusing the
  five-bucket daily classification and caches; monthly sums to month
  length, yearly to 365, validated against the published rows (median
  yearly-mean diff 0.3 days, worst 9.3 at sparse-coverage Colorado
  Springs; per-year coverage shipped and flagged under 80%).
- Mobile: secondary table columns hidden under 640px so rank/city/snow/
  rain/blue/gray fit without horizontal scrolling; sticky header and
  sticky city column; verified by screenshot at 390x844 and 1280x900.
- MCP get_city gained detail=True returning the seasonal data; the
  monthly-yearly JSON is bundled as package data and lazy-loaded.
