# Gray-sky city rankings

## What this is

A stack ranking, least to most overcast/cloudy days, for U.S. cities that have an official NOAA Comparative Climatic Data (CCD) sky-cover station record, split by city population tier:

- Small: 25,000 to 99,999
- Mid-size: 100,000 to 499,999
- Large: 500,000 or more

There is no universal official definition of small, mid-size, and large city, so these cutoffs are stated rather than implied.

## The accounting problem

Blue-sky, partly cloudy, and overcast/cloudy days are mutually exclusive sky categories. In NOAA CCD they are based on average daylight sky cover:

- Clear/blue: 0 to 3/10 sky cover
- Partly cloudy: 4/10 to 7/10
- Cloudy/overcast: 8/10 to 10/10

Those three sum to about 365 days per year, subject to rounding in the published integer table.

Rain and snow days do **not** belong in that same sum. A rainy day is usually also a cloudy or partly cloudy day, and a day can have both rain and snow. Adding clear + partly cloudy + cloudy + rain + snow double-counts days and exceeds 365. NOAA's CCD notes explicitly warn that frequency of days with precipitation should not be considered frequency of cloudy days, and that precipitation includes the liquid-water equivalent of frozen precipitation.

So this dataset uses two ledgers:

1. **Sky ledger (sums to ~365):** clear/blue, partly cloudy, cloudy/overcast from NOAA CCD through 2023.
2. **Precipitation ledger (overlaps the sky ledger):** rain and snow day counts computed from GHCN-Daily station records for 1991-2020.

A five-category, mutually exclusive version is possible only by imposing a priority rule on daily records, for example snow first, then rain, then overcast, then partly cloudy, then clear. That changes the meaning of overcast to "dry overcast" and is a constructed classification, not an official NOAA count.

## Sources

- NOAA National Centers for Environmental Information, Comparative Climatic Data (CCD): https://www.ncei.noaa.gov/products/land-based-station/comparative-climatic-data
  - Cloudiness table used here: `clpcdy23.txt`, data through 2023, mean number of days clear, partly cloudy, and cloudy. Each station average is over its own period of record; the CSV includes `cloud_record_years`.
  - CCD tables outline climate conditions at major U.S. weather observing stations; they are not a census of every incorporated place.
- NOAA NCEI GHCN-Daily documentation: https://www.ncei.noaa.gov/data/daily-summaries/doc/GHCND_documentation.pdf
  - `PRCP` is precipitation; `SNOW` is snowfall. In the fixed-width `.dly` files used here, PRCP is tenths of millimeters and SNOW is millimeters.
  - Rain day in this dataset: PRCP at least 0.01 inch (implemented as at least 3 tenths of a millimeter, the first integer tenth above 0.254 mm) and SNOW below 0.1 inch. Mixed rain-and-snow days with measurable snow are counted as snow, not rain.
  - Snow day: SNOW at least 0.1 inch (implemented as at least 3 mm, the first integer millimeter above 2.54 mm).
  - Period: 1991-2020, February 29 excluded. Precipitation days use all valid PRCP days; snow days use all valid SNOW days; mixed/snow precipitation days are estimated from days with both elements present; rain days are full-period precipitation days minus estimated mixed/snow precipitation days. Counts are scaled to a 365-day year by their valid-day denominators. This element-specific approach is necessary because SNOW is unreported in many years at warm stations, so requiring both elements on the same day would blank most rain/snow counts and bias rain estimates toward SNOW-reporting years. The CSV includes PRCP, SNOW, and both-element coverage fractions so low-coverage estimates are visible.
- U.S. Census Bureau, City and Town Population Totals: 2020-2025, Vintage 2025: https://www.census.gov/data/tables/time-series/demo/popest/2020s-total-cities-and-towns.html
  - Population tier uses July 1, 2025 incorporated-place estimates, except Hilo and Kahului, Hawaii CDPs, which use 2020 Census CDP populations because Hawaii has no incorporated places in the subcounty estimates file.

## Universe and exclusions

- Starting point: 270 rows in NOAA CCD cloudiness table.
- Excluded: Puerto Rico and Pacific stations, stations that are not a single city (for example Mount Washington, Quillayute, Sexton Summit, Cape Hatteras, Block Island), multi-city stations where assigning one city's population would be arbitrary (for example Midland-Odessa, Greenville-Spartanburg, Bristol/Johnson City/Kingsport, Greensboro/Winston-Salem/High Point), duplicate stations for the same city, and places below 25,000 population.
- One station per city. Where duplicates existed, the longer-record airport station was generally kept: Seattle-Tacoma over Seattle downtown, Los Angeles Airport over Los Angeles City Office, New York LaGuardia over JFK and Central Park, Harrisburg International over the city station, Omaha Eppley over Omaha North, Washington National over Washington Dulles.
- Kalispell GHCN record is USC00244558 (Kalispell Glacier Airport) and Yuma precipitation/snow use USW00003145 (Yuma MCAS), the successor station record, because the CCD WBAN records do not have usable 1991-2020 GHCN daily files.
- Dallas-Fort Worth station is assigned to Dallas; Greater Cincinnati Airport station is assigned to Cincinnati; Minneapolis-St. Paul station is assigned to Minneapolis. These are flagged by the station name in the CSV.

## Exactness limits

- CCD sky counts are published as rounded integer annual means over station-specific periods of record, not a common 1991-2020 normal. Small rank differences of one or two cloudy days should not be treated as exact climate differences.
- Rain/snow counts use a common 1991-2020 period but a different source and period from the sky ledger. They are exact counts under the stated thresholds and coverage rule, not exact measures of every rain or snow occurrence: trace precipitation, mixed precipitation, observation-time differences, and missing snowfall reports are not fully captured.
- City population is the incorporated place or CDP population, not metro population. A large metro suburb can therefore be classed small or mid-size, and a consolidated city-county can be classed larger than its urban core feels.
- Airport stations can differ from downtown conditions, especially for cloud cover near coasts, lakes, and mountains.

## Five-bucket version (sums to 365)

Files: `gray-sky-five-bucket.csv`, `gray-sky-five-bucket.png`, built by `build_five_bucket.py` (chart: `make_chart_five_bucket.py`). Same 190 cities and tiers as above.

The five requested categories are not naturally mutually exclusive: a rainy day is usually also overcast, and a day can have both rain and snow. The five-bucket version therefore uses an explicit priority rule so each classified day lands in exactly one bucket:

1. **Snow**: snowfall at least 0.1 inch (SNOW at least 3 mm).
2. **Rain**: precipitation at least 0.01 inch (PRCP at least 3 tenths of a millimeter) with snowfall below 0.1 inch.
3. **Dry overcast**: no qualifying precipitation, mean daylight sky cover above 7/10.
4. **Partly cloudy**: no qualifying precipitation, mean daylight sky cover above 3/10 and at most 7/10.
5. **Blue/clear**: no qualifying precipitation, mean daylight sky cover at most 3/10.

`total_gray = snow + rain + dry_overcast`; cities are ranked within each tier from least to most total_gray. The prior CCD cloudy-day rank is kept in the CSV (`ccd_rank_least_gray`) for comparison. Bucket counts sum to 365 by construction (364.9-365.1 after rounding), not because rain and snow are naturally disjoint from sky categories.

Method choices, all documented because each one moves the numbers:

- Period 1991-2020, February 29 excluded. Counts are scaled to a 365-day year by classified days; `coverage` in the CSV is classified days divided by 10,950. Median coverage is 0.984; the lowest is Denver at 0.810 (2013 ISD file missing and pre-1995 precipitation gaps), then Yuma at 0.867. No city is below 0.80.
- Sky source is hybrid because ISD-lite sky codes collapse after 2012 (Seattle missing fraction 0.003 in 2012, 0.343 in 2013, 0.572 in 2020; overcast-code counts fall by more than 80 percent). 1991-2012 uses ISD-lite hourly sky codes; 2013-2020 uses ISD full-format FM-15 cloud-layer (GA1-GA6) coverage, taking the maximum layer code, with CLR/SKC reports as clear. URLs: https://noaa-isd-pds.s3.amazonaws.com/isd-lite/data/{year}/{USAF}-{WBAN}-{year}.gz and https://noaa-isd-pds.s3.amazonaws.com/data/{year}/{USAF}-{WBAN}-{year}.gz
- Local date comes from station latitude/longitude (timezonefinder + zoneinfo). A daylight observation is one with the sun above the horizon at observation time (astral). A classified sky day needs at least 4 valid daylight sky observations. Obscured/partial-obscuration/missing codes are invalid.
- Sky codes are mapped to tenths at category midpoints, not nominal oktas: code 0=0, 1=1.25, 2=1.875, 3=3.75, 4=4.375, 5=6.25, 6=7.5, 7=7.5, 8=10. In the ASOS era code 7 is the broken-cloud category (5-7 oktas), not literally 7 oktas; nominal-okta mapping made Seattle and Pittsburgh far grayer than their CCD values in prototype tests. This is a modeling choice, and the blue/partly split is the most sensitive output.
- Precipitation is GHCN-Daily from the cached station files. Missing SNOW is treated as no measurable snow; missing PRCP makes the day unclassified. The missing-SNOW assumption mainly affects warm stations where snowfall reporting lapses, but it can undercount snow where reporting gaps occur in colder places.
- Station successors: where the primary ISD code has no usable sky file for a year (missing file, or a file with fewer than 2,000 usable sky observations), same-WBAN/same-ICAO predecessor or successor codes from ISD history are used, including the 1998-2004 renumbering gap. Manual overrides: Yuma uses 722800-99999 and Yuma MCAS 740035-03145 after the CCD station ends; Denver uses Stapleton 724690-23062 for pre-DIA years; Eureka sky comes from Arcata Airport 725945-24283 and Oak Ridge sky from Knoxville McGhee Tyson 723260-13891 because their own stations report sky too sparsely (precipitation stays with the city's GHCN record). Every successor use is flagged in the CSV `successor_note` column. Remaining single missing station-years: Williston 2020, Helena 2014, Lewiston 2011, Columbia MO 2014, Denver 2013, Fort Myers 1997, Austin 2000.

Validation:

- Bucket sums are 364.9-365.1 for all 190 cities; tier ranks are monotonic in total_gray.
- Five-bucket rain/snow track the prior CSV closely: median rain difference +0.5 days, median snow difference 0.0 days. Largest snow shortfall is about 10 days at northern stations where missing SNOW is treated as no snow.
- Sky-only marginals (blue/partly/overcast before the priority rule, in the CSV as `sky_blue`/`sky_partly`/`sky_overcast`) differ from CCD, median overcast 39 days lower and blue 24 days higher. That gap is expected, not a bug: CCD means cover station-specific long periods dominated by manual observers who saw total sky including high cirrus, while 1991-2020 ISD is mostly ASOS ceilometer data that only detects clouds below about 12,000 feet. Interior-West cities show the largest gaps. Sanity cities: Seattle 45.4/87.0/232.6 vs CCD 58/82/226; Pittsburgh 37.2/112.5/215.2 vs 59/103/203; Juneau 36.3/48.3/280.4 vs 44/41/280; Phoenix 157.0/138.3/69.7 vs 211/85/70.
- Pittsburgh: snow 40.2, rain 119.4, dry overcast 79.9, partly 89.3, blue 36.1, total gray 239.5, rank 88 of 91 mid-size cities (CCD cloudy rank 85 of 91). The popular "Pittsburgh is the cloudiest city" claim traces to fewest annual sunshine hours among major cities (about 2,021 hours/year in the World Atlas ranking summarized by USA Today), not most cloudy days; by cloudy or total-gray days, Syracuse, Anchorage, and Rochester are grayer in its tier, Seattle is grayer among large cities, and Hilo and Juneau are far grayer among small cities.

Exactness limits specific to this version: the five buckets are a constructed classification of daily records under the stated priority rule, thresholds, daylight definition, and sky-code mapping. They are reproducible from `build_five_bucket.py`, but they are not official NOAA counts, and small differences between nearby cities should not be treated as exact climate differences.
