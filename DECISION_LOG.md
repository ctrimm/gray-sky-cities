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

- City subroutes (2026-12-31): user-tested the site as a manual tester
  (desktop 1280x900, mobile 390x844, Playwright + stock Chrome). 59 flows
  passed; defects found and fixed: Esc did not close detail, chart PNGs
  were not download links, map dots / table headers / city names were not
  keyboard-operable, mobile + button was a 22px tap target, map dots were
  3.5px tap targets, heatmap month initials were ambiguous. Fixes: real
  links everywhere, keyboard focus + Enter/Space on dots and sortable
  headers (aria-sort), 34px + button, invisible 18-unit map hit circles,
  three-letter heatmap months, PNG download links.
- Each city is now a static generated page at docs/city/<slug>/index.html
  (e.g. city/pittsburgh-pa/, portland-or vs portland-me) instead of an
  in-page ?city= panel: clean shareable URLs, per-city title/meta/
  canonical, prev/next-by-gray navigation, sitemap.xml + robots.txt.
  Pages share vendored JS and the monthly-yearly JSON via relative paths
  (~20 KB HTML each, no per-city asset duplication). Old ?city=City,ST
  links redirect to the subroute; ?compare= is unchanged. Esc on a city
  page returns to the index; browser back/forward work naturally.
  Re-verified after the change: 64 automated flows pass (1 initial miss
  on hit-target size, fixed by enlarging hit circles), zero console
  errors, screenshots at desktop and mobile including Pittsburgh page
  and replay mid-play.

- Forecast Atlas /future/ (2026-12-31): Cory asked for a futuristic version
  with Neon (Antigravity CLI on the Mac Studio, gemini-4-neon-high; Gemini
  pool 96% weekly remaining) reviewing/creating the design and Google
  TimesFM forecasting 2032/2052. Neon ran in the Studio GUI session via a
  LaunchAgent (booted out and plist deleted after), reviewed the repo clone,
  and produced NEON_REVIEW.md ("Noctilucent Atlas": dark twilight
  observatory, epistemic honesty plaque, uncertainty halos, horizon
  refocus cyan 2032 -> violet 2052). Implemented faithfully: hero plaque +
  uncertainty-first telemetry, animated map scrubber 1991-2052 with halos
  and regime fold, Shifting Skies dumbbells with null-crossing muting,
  explorer table with whiskers, compare trajectories, 190 future city pages
  with fan chart, bucket shift, seasonal ribbon. Deviations: overall
  190-bar chart replaced by explorer table per Neon; quick-jump search
  modal and roving tabindex skipped; seasonal strip is percentage points.
- Forecasting: TimesFM 2.5 200M PyTorch (google/timesfm-2.5-200m-pytorch,
  timesfm package 3.0.2) run on the Mac Studio CPU at nice priority
  alongside training arms (sandbox HF download stalled through the egress
  proxy). Yearly bucket + total-gray series (30 pts) and monthly total-gray
  (360 pts) per city, horizon 2021-2052, quantile outputs; bucket
  composition anchored to total-gray median, renormalized to 365; monthly
  model annual sums cross-check yearly medians within a few days.
  Honesty: labeled everywhere as statistical extrapolation, not a climate
  model. Headline result is uncertainty: median 80% interval width 69 d
  (2032) / 86 d (2052), 0/190 cities clear their historical average.
  Pittsburgh 2032 median 242 (80% PI 221-263), 2052 242 (219-264) vs 240
  observed. Grayest 2052: Hilo 292; least gray: Yuma 41.
- MCP get_city detail=True now includes forecast_2032_2052 (quantiles,
  shift, P(grayer), rank, bucket medians, caveat). 14 tests pass.
  Screenshot/user-tested desktop 1280x900 + mobile 390x844: horizon
  toggle, play/scrub across 2020 fold, metric modes, search, city pages;
  zero console errors, no mobile overflow after fixes.

## 2027-01-01: Meld - one unified Noctilucent Atlas site

The light observed site and the dark /future/ Forecast Atlas are now one
site under the Noctilucent Atlas identity everywhere. scripts/build_site.py
is the single builder; scripts/build_future.py is a retired stub that
delegates to it; shared assets moved from scripts/future/ to scripts/site/
(atlas.css, atlas-home.js, atlas-city.js) and are copied to docs/assets/
at build time. Old /future/ and /future/city/<slug>/ URLs are
meta-refresh redirects (to ../ and ../../../city/<slug>/#forecast);
sitemap is 191 URLs with no /future/.

Kept from the observed site: five-bucket + CCD ledgers and caveats,
Recharts overall/by-tier charts, compare bucket bars + table (now with
2032/2052 median [80% PI] and P(grayer) rows), sticky-header table with
search/sort/tier filter/CCD toggle (plus sortable 2032 and 2052 median
[80% PI] columns, muted when the interval crosses the average),
Pittsburgh callout (now with its forecast), sources, downloadable PNGs,
city seasonal/heatmap/replay, prev/next by observed gray, ?city=
redirect, ?compare=City,ST sharing (slug form from /future/ links also
accepted).

Kept from /future/: dark design system and horizon refocus (cyan 2032,
violet 2052), hero honesty plaque and uncertainty telemetry, map year
scrubber 1991-2052 with regime pill, uncertainty halos, and
Total/Shift/Uncertainty encodings, Shifting Skies dumbbells with
hollow null-crossing dots, compare trajectories with 80% bands, city
horizon triad / fan chart / bucket shift / seasonal ribbon (now the
#forecast section of each city page), model card.

Dropped: the separate /future/ explorer table with whisker column (the
main table absorbed its forecast columns; dumbbells carry the whisker
story), the Observed/Forecast realm pills (replaced by section nav +
horizon toggle), and per-page JSON fetches on city pages (each embeds
its own seasonal + forecast slices, ~16 KB HTML; the homepage still
lazy-fetches future-series.json for scrubber/compare). Honesty rules
unchanged: intervals wherever forecasts appear, hollow/muted
null-crossing shifts, "statistical extrapolation, not a climate model"
labeling, caveats up front.
