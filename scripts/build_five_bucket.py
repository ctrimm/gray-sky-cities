#!/usr/bin/env python3
"""Five-bucket mutually exclusive gray-sky ranking, 1991-2020.

Buckets (priority order): snow > rain > dry overcast > partly cloudy > blue/clear.
They sum to 365 by construction (counts scaled by valid classified days).

Sky source (hybrid, because ISD-lite sky codes collapse in 2013-14):
  1991-2012: ISD-lite hourly sky code (0-8 oktas / ASOS categories).
  2013-2020: ISD full-format GA1-GA6 cloud-layer coverage codes from routine
             FM-15 reports; total sky = max layer code. GA category codes
             (00 CLR, 02 FEW, 04 SCT, 07 BKN, 08 OVC) match the ISD-lite
             ASOS-era category codes, so one mapping serves both eras.
Sky code -> tenths uses category midpoints, not nominal oktas: in the ASOS era
code 7 is BKN (5-7 oktas, midpoint 7.5/10), not 7 oktas (8.75/10). The nominal
mapping overstates overcast days by ~30-40/yr vs NOAA CCD at Seattle/Pittsburgh;
category midpoints land within ~7-12 days. See README.

Daily sky class: mean of valid daylight observations (sun above horizon by
astral solar elevation at station lat/lon; local date via timezonefinder +
zoneinfo). Clear/blue mean <=3/10, partly >3 to <=7/10, overcast >7/10.
At least 4 valid daylight observations required.

Precipitation: cached GHCN-Daily .dly (PRCP tenths of mm, SNOW mm).
Snow day SNOW >=3mm (~0.1in); else rain day PRCP >=3 tenths mm (~0.01in).
Missing SNOW treated as no measurable snow; missing PRCP = unclassified.
Feb 29 excluded everywhere.
"""
import concurrent.futures
import csv
import gzip
import pathlib
import random
import re
import threading
import time
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import pandas as pd
import requests
from astral import Observer
from astral.sun import elevation
from timezonefinder import TimezoneFinder

BASE = pathlib.Path.home() / "workspace/gray-sky-cities"
DATA = BASE / "data"
LITE_CACHE = DATA / "isd-lite"
FULL_CACHE = DATA / "isd-full"
YEARS_LITE = list(range(1991, 2013))
YEARS_FULL = list(range(2013, 2021))
TENTHS = {0: 0.0, 1: 1.25, 2: 1.875, 3: 3.75, 4: 4.375, 5: 6.25, 6: 7.5, 7: 7.5, 8: 10.0}
MIN_DAYLIGHT_OBS = 4
# Manual station successors where automatic matching fails (documented in README):
#  Yuma: CCD station ends 1997; Yuma MCAS (740035-03145) is the successor.
#  Oak Ridge: CCD/ATDL station reports no sky; Oak Ridge airport KOQT used.
#  Denver: pre-DIA years from Stapleton (724690-23062).
MANUAL_OVERRIDES = {
    "Yuma|AZ": ["740035-03145", "722800-99999", "722801-99999"],
    "Oak Ridge|TN": ["724270-53868", "723246-53868", "724270-99999"],
    "Denver|CO": ["724690-23062", "724670-03017"],
}
# Eureka Woodley Island reports sky too sparsely to classify days;
# Arcata Airport (KACV, ~19km north) sky used for all years, precip stays Eureka.
FORCE_CODE = {"Eureka|CA": "725945-24283",
              # Oak Ridge airport sky record is too sparse/short; Knoxville
              # McGhee Tyson (KTYS, ~35km) sky used, precip stays Oak Ridge.
              "Oak Ridge|TN": "723260-13891"}


_sky_ok_cache = {}
def sky_ok(kind, code, year):
    """True if the cached file has at least 2000 usable sky observations.
    Some station-year files exist but carry no sky codes (e.g. Baton Rouge
    predecessor 2005); existence alone is not coverage."""
    key = (kind, code, year)
    if key not in _sky_ok_cache:
        path = cache_path(kind, code, year)
        ok = False
        if path.exists():
            text = gzip.decompress(path.read_bytes()).decode(errors="ignore")
            n = 0
            if kind == "lite":
                for ln in text.splitlines():
                    parts = ln.split()
                    if len(parts) >= 10 and parts[9] in "012345678":
                        n += 1
            else:
                for ln in text.splitlines():
                    if ln[41:46].strip() != "FM-15":
                        continue
                    if re.search(r"GA[1-6]\d\d", ln) or " CLR" in ln or " SKC" in ln:
                        n += 1
            ok = n >= 2000
        _sky_ok_cache[key] = ok
    return _sky_ok_cache[key]

def cache_path(kind, code, year):
    d = LITE_CACHE if kind == "lite" else FULL_CACHE
    return d / f"{code}-{year}.gz"


def url_for(kind, code, year):
    if kind == "lite":
        return f"https://noaa-isd-pds.s3.amazonaws.com/isd-lite/data/{year}/{code}-{year}.gz"
    return f"https://noaa-isd-pds.s3.amazonaws.com/data/{year}/{code}-{year}.gz"


_local = threading.local()


def _session():
    if not hasattr(_local, "s"):
        _local.s = requests.Session()
    return _local.s


def fetch_one(job):
    kind, code, year = job
    path = cache_path(kind, code, year)
    if path.exists() and path.stat().st_size > 1000:
        return job, True
    miss = path.with_suffix(".404")
    if miss.exists():
        return job, False
    for attempt in range(3):
        try:
            r = _session().get(url_for(kind, code, year), timeout=60)
            if r.ok and len(r.content) > 1000:
                path.write_bytes(r.content)
                return job, True
            if r.status_code == 404:
                miss.write_text("404")
                return job, False
        except Exception:
            pass
        time.sleep(2 * (attempt + 1))
    return job, False


def download(jobs, label):
    jobs = sorted(set(jobs))
    random.Random(42).shuffle(jobs)
    got = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=24) as ex:
        for job, ok in ex.map(fetch_one, jobs):
            got += ok
    print(f"{label}: {got}/{len(jobs)} files present", flush=True)
    return got


def load_history():
    hist = pd.read_csv(DATA / "isd-history.csv", dtype=str)
    hist.columns = [c.strip().strip('"') for c in hist.columns]
    for c in hist.columns:
        hist[c] = hist[c].astype(str).str.strip().str.strip('"')
    hist["WBAN"] = hist.WBAN.str.zfill(5)
    hist["USAF"] = hist.USAF.str.zfill(6)
    hist["BEGIN_I"] = pd.to_numeric(hist.BEGIN, errors="coerce")
    hist["END_I"] = pd.to_numeric(hist.END, errors="coerce")
    hist["LAT_F"] = pd.to_numeric(hist.LAT, errors="coerce")
    return hist


def fallback_candidates(hist, usaf, wban, year):
    """Alternate USAF-WBAN codes for the same station in a given year.

    Restricted to history records overlapping that year, ordered same-WBAN
    first, then same-ICAO, then same-USAF. Without the year filter the
    candidate list explodes (thousands of renumbered records)."""
    prim = hist[(hist.USAF == usaf) & (hist.WBAN == wban)]
    icao = prim.iloc[0].ICAO if len(prim) else ""
    # No BEGIN/END filter: history periods are unreliable for the 1998-2004
    # renumbering gap (e.g. Harrisburg predecessor file exists for 2000 even
    # though its history record does not overlap). S3 existence is the test.
    cand = hist[(hist.LAT_F != 0)
                & ((hist.WBAN == wban)
                   | ((hist.USAF == usaf) & (usaf != "999999"))
                   | ((hist.ICAO == icao) & (icao != "")))]
    def rank(r):
        return (0 if r.WBAN == wban else 1 if icao and r.ICAO == icao else 2)
    cand = cand.assign(rank=cand.apply(rank, axis=1)).sort_values(
        ["rank", "END_I"], ascending=[True, False])
    codes = []
    for _, r in cand.iterrows():
        code = f"{r.USAF}-{r.WBAN}"
        if code != f"{usaf}-{wban}" and code not in codes:
            codes.append(code)
    # 1998-2004 renumbering gap: many stations filed under WBAN 99999
    for variant in [f"{usaf}-99999"] + [f"{c.split('-')[0]}-99999" for c in list(codes)]:
        if variant != f"{usaf}-{wban}" and variant not in codes:
            codes.append(variant)
    return codes[:16]


def parse_ghcn(path):
    vals = {}
    if not path.exists():
        return vals
    for line in path.read_bytes().decode(errors="ignore").splitlines():
        if len(line) < 21:
            continue
        try:
            year = int(line[11:15]); month = int(line[15:17])
        except ValueError:
            continue
        if not (1991 <= year <= 2020):
            continue
        elem = line[17:21].strip()
        if elem not in ("PRCP", "SNOW"):
            continue
        for d in range(31):
            raw = line[21 + d * 8:21 + d * 8 + 5].strip()
            if not raw:
                continue
            try:
                v = int(raw)
            except ValueError:
                continue
            if v == -9999:
                continue
            day = d + 1
            if month == 2 and day >= 29:
                continue
            if day > 30 and month in (4, 6, 9, 11):
                continue
            vals.setdefault(date(year, month, day), {})[elem] = v
    return vals


def sky_observations(kind, code, year):
    """Yield (utc_datetime, sky_code) for one station-year file, if cached."""
    path = cache_path(kind, code, year)
    if not (path.exists() and path.stat().st_size > 1000):
        return
    try:
        text = gzip.decompress(path.read_bytes()).decode(errors="ignore")
    except Exception:
        return
    for ln in text.splitlines():
        if kind == "lite":
            p = ln.split()
            if len(p) < 10:
                continue
            try:
                sky = int(p[9])
                dt = datetime(int(p[0]), int(p[1]), int(p[2]), int(p[3]), tzinfo=timezone.utc)
            except ValueError:
                continue
            if sky in TENTHS:
                yield dt, sky
        else:
            if ln[41:46].strip() != "FM-15":
                continue
            vals = [int(g) for g in re.findall(r"GA[1-6](\d\d)", ln) if int(g) in TENTHS]
            if not vals:
                if " CLR" in ln or " SKC" in ln:
                    vals = [0]
                else:
                    continue
            try:
                dt = datetime.strptime(ln[15:23] + ln[23:27], "%Y%m%d%H%M").replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            yield dt, max(vals)


def classify_city(args):
    row, code_by_year = args
    tf = TimezoneFinder()
    tzname = tf.timezone_at(lat=row["lat"], lng=row["lon"]) or "UTC"
    tz = ZoneInfo(tzname)
    obs = Observer(row["lat"], row["lon"])
    per_day = defaultdict(list)
    for year in YEARS_LITE + YEARS_FULL:
        kind = "lite" if year in YEARS_LITE else "full"
        code = code_by_year.get(year)
        if not code:
            continue
        for dt, sky in sky_observations(kind, code, year):
            if elevation(obs, dt) <= 0:
                continue
            local = dt.astimezone(tz).date()
            if local.month == 2 and local.day == 29:
                continue
            if not (1991 <= local.year <= 2020):
                continue
            per_day[local].append(TENTHS[sky])
    ghcn = parse_ghcn(DATA / "ghcn" / f"{row['ghcn_id']}.dly")
    buckets = Counter()
    sky_marginal = Counter()
    classified = 0
    for d, vals in per_day.items():
        if len(vals) < MIN_DAYLIGHT_OBS:
            continue
        mean = sum(vals) / len(vals)
        sky = "blue" if mean <= 3 else "partly" if mean <= 7 else "overcast"
        sky_marginal[sky] += 1
        precip = ghcn.get(d, {})
        if "PRCP" not in precip:
            continue
        classified += 1
        snow = precip.get("SNOW", 0)
        if snow >= 3:
            buckets["snow"] += 1
        elif precip["PRCP"] >= 3:
            buckets["rain"] += 1
        elif sky == "overcast":
            buckets["dry_overcast"] += 1
        elif sky == "partly":
            buckets["partly"] += 1
        else:
            buckets["blue"] += 1
    scale = 365 / classified if classified else 0
    sky_total = sum(sky_marginal.values())
    sky_scale = 365 / sky_total if sky_total else 0
    out = {
        "classified_days": classified,
        "coverage": round(classified / (30 * 365), 4),
        "sky_valid_days": sky_total,
        "tz": tzname,
    }
    for k in ["snow", "rain", "dry_overcast", "partly", "blue"]:
        out[k] = round(buckets[k] * scale, 1)
    out["total_gray"] = round(out["snow"] + out["rain"] + out["dry_overcast"], 1)
    for k in ["blue", "partly", "overcast"]:
        out[f"sky_{k}"] = round(sky_marginal[k] * sky_scale, 1)
    return out


def main():
    LITE_CACHE.mkdir(parents=True, exist_ok=True)
    FULL_CACHE.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(BASE / "station-map.csv", dtype={"wban": str, "usaf": str})
    df["wban"] = df.wban.str.zfill(5)
    df["usaf"] = df.usaf.str.zfill(6)
    df["primary_code"] = df.usaf + "-" + df.wban
    hist = load_history()

    # Phase 1: primary station files (retry old 404 markers; some were transient)
    for marker in list(LITE_CACHE.glob("*.404")) + list(FULL_CACHE.glob("*.404")):
        marker.unlink()
    jobs = []
    for _, r in df.iterrows():
        code = FORCE_CODE.get(r.city + "|" + r.state, r.primary_code)
        jobs += [("lite", code, y) for y in YEARS_LITE]
        jobs += [("full", code, y) for y in YEARS_FULL]
    download(jobs, "primary ISD files")

    # Phase 2: successor codes for missing years
    code_by_year = {}
    successor_notes = {}
    fallback_jobs = []
    city_fallbacks = {}
    for _, r in df.iterrows():
        years = {}
        missing = []
        primary = FORCE_CODE.get(r.city + "|" + r.state, r.primary_code)
        for y in YEARS_LITE + YEARS_FULL:
            kind = "lite" if y in YEARS_LITE else "full"
            if sky_ok(kind, primary, y):
                years[y] = primary
            else:
                missing.append(y)
        code_by_year[r.city + "|" + r.state] = years
        if missing:
            manual = MANUAL_OVERRIDES.get(r.city + "|" + r.state, [])
            cands_by_year = {y: manual + [c for c in
                             fallback_candidates(hist, r.usaf, r.wban, y)
                             if c not in manual] for y in missing}
            city_fallbacks[r.city + "|" + r.state] = (missing, cands_by_year)
            for y in missing:
                kind = "lite" if y in YEARS_LITE else "full"
                fallback_jobs += [(kind, c, y) for c in cands_by_year[y]]
    if fallback_jobs:
        download(fallback_jobs, "successor-candidate ISD files")
    for _, r in df.iterrows():
        key = r.city + "|" + r.state
        if key not in city_fallbacks:
            continue
        missing, cands_by_year = city_fallbacks[key]
        used = []
        for y in missing:
            kind = "lite" if y in YEARS_LITE else "full"
            for c in cands_by_year[y]:
                if sky_ok(kind, c, y):
                    code_by_year[key][y] = c
                    if c not in used:
                        used.append(c)
                    break
        still = [y for y in missing if y not in code_by_year[key]]
        successor_notes[key] = (
            f"primary {r.primary_code} missing {len(missing)}y; "
            f"successor code(s) {', '.join(used) if used else 'none found'}"
            + (f"; still missing {still}" if still else "")
        )
        print("SUCCESSOR", r.city, r.state, successor_notes[key], flush=True)

    # Phase 3: classify (parallel by city)
    tasks = []
    for _, r in df.iterrows():
        tasks.append((r.to_dict(), code_by_year[r.city + "|" + r.state]))
    with concurrent.futures.ProcessPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(classify_city, tasks))
    res = pd.DataFrame(results)
    out = pd.concat([df.reset_index(drop=True), res], axis=1)
    out["successor_note"] = [successor_notes.get(c + "|" + s, "") for c, s in zip(out.city, out.state)]
    out["bucket_sum"] = out[["snow", "rain", "dry_overcast", "partly", "blue"]].sum(axis=1).round(1)

    # Rank within tier by total_gray ascending; keep prior CCD rank
    out = out.rename(columns={"rank_least_gray": "ccd_rank_least_gray"})
    out["rank_least_total_gray"] = None
    for tier, grp in out.groupby("tier"):
        order = grp.sort_values(["total_gray", "dry_overcast", "city"]).index
        for i, idx in enumerate(order, 1):
            out.loc[idx, "rank_least_total_gray"] = i
    tier_order = {"small": 0, "mid": 1, "large": 2}
    out = out.sort_values(by=["tier", "rank_least_total_gray"],
                          key=lambda s: s.map(tier_order) if s.name == "tier" else s)

    cols = ["tier", "rank_least_total_gray", "ccd_rank_least_gray", "city", "state", "pop",
            "snow", "rain", "dry_overcast", "partly", "blue", "total_gray", "bucket_sum",
            "coverage", "classified_days", "sky_blue", "sky_partly", "sky_overcast",
            "blue_clear_days", "partly_cloudy_days", "overcast_cloudy_days",
            "rain_days_no_measurable_snow_1991_2020", "snow_days_1991_2020",
            "station", "primary_code", "ghcn_id", "successor_note", "tz", "lat", "lon"]
    out[cols].to_csv(BASE / "gray-sky-five-bucket.csv", index=False)
    print("wrote gray-sky-five-bucket.csv", len(out), "rows")

    # Validation
    print("bucket_sum range", out.bucket_sum.min(), out.bucket_sum.max())
    print("coverage: min", out.coverage.min(), "median", out.coverage.median(),
          "below 0.80:", int((out.coverage < 0.80).sum()))
    low = out[out.coverage < 0.80][["tier", "city", "state", "coverage", "successor_note"]]
    if len(low):
        print(low.to_string(index=False))
    for city in ["Seattle", "Phoenix", "Pittsburgh", "Juneau"]:
        r = out[out.city == city].iloc[0]
        print(f"{city}: sky marginal ours {r.sky_blue}/{r.sky_partly}/{r.sky_overcast} "
              f"vs CCD {r.blue_clear_days}/{r.partly_cloudy_days}/{r.overcast_cloudy_days}; "
              f"five-bucket snow {r.snow} rain {r.rain} dry_overcast {r.dry_overcast} "
              f"partly {r.partly} blue {r.blue} total_gray {r.total_gray} "
              f"rank {r.rank_least_total_gray} in {r.tier} (CCD rank {r.ccd_rank_least_gray}); "
              f"prior rain/snow {r.rain_days_no_measurable_snow_1991_2020}/{r.snow_days_1991_2020}; "
              f"coverage {r.coverage}")
    for tier in ["small", "mid", "large"]:
        sub = out[out.tier == tier]
        print(f"\n{tier} least total_gray:")
        print(sub.head(6)[["rank_least_total_gray", "city", "state", "snow", "rain",
                           "dry_overcast", "partly", "blue", "total_gray", "coverage"]].to_string(index=False))
        print(f"{tier} most total_gray:")
        print(sub.tail(6)[["rank_least_total_gray", "city", "state", "snow", "rain",
                           "dry_overcast", "partly", "blue", "total_gray", "coverage"]].to_string(index=False))


if __name__ == "__main__":
    main()
