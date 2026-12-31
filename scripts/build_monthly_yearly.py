#!/usr/bin/env python3
"""Per-city monthly + yearly five-bucket aggregation, 1991-2020.

Reuses the exact daily classification from the five-bucket build
(~/workspace/gray-sky-cities/build_five_bucket.py) and its cached ISD/GHCN
files; no downloads. Emits src/gray_sky_mcp/data/monthly-yearly.json:

  {"City, ST": {
     "m": [[snow,rain,dry,partly,blue] x 12],   # avg days in month, sums to month length (Feb=28)
     "y": [[snow,rain,dry,partly,blue,total_gray] x 30],  # per year, sums to 365
     "h": [[gray days x 12] x 30],              # month-year gray, scaled to month length; -1 if <10 classified days
     "yc": [classified-day fraction x 30]}}     # per-year coverage; sparse years are scaled up and noisier

Yearly rows are equal-weighted when averaged, while the published annual
row weights by classified days, so sparse-coverage cities can differ by a
few days (worst observed ~8) between the yearly mean and the published row.

Scaling mirrors the annual build: counts scaled by classified days in the
period (month / year / month-year). Feb 29 excluded everywhere.
Run with the gray-sky-cities venv python (astral/timezonefinder/pandas).
"""
import concurrent.futures
import importlib.util
import json
import pathlib
import sys
from collections import Counter, defaultdict
from zoneinfo import ZoneInfo

from astral import Observer
from astral.sun import elevation
from timezonefinder import TimezoneFinder

SRC = pathlib.Path.home() / "workspace/gray-sky-cities"
REPO = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("bfb", SRC / "build_five_bucket.py")
bfb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bfb)

BUCKETS = ["snow", "rain", "dry_overcast", "partly", "blue"]
MONTH_DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
YEARS = list(range(1991, 2021))


def code_by_year_all(df):
    """Same primary/successor selection as build_five_bucket.main, cache only."""
    hist = bfb.load_history()
    out = {}
    for _, r in df.iterrows():
        primary = bfb.FORCE_CODE.get(r.city + "|" + r.state, r.primary_code)
        years, missing = {}, []
        for y in YEARS:
            kind = "lite" if y in bfb.YEARS_LITE else "full"
            if bfb.sky_ok(kind, primary, y):
                years[y] = primary
            else:
                missing.append(y)
        if missing:
            manual = bfb.MANUAL_OVERRIDES.get(r.city + "|" + r.state, [])
            for y in missing:
                kind = "lite" if y in bfb.YEARS_LITE else "full"
                cands = manual + [c for c in
                                  bfb.fallback_candidates(hist, r.usaf, r.wban, y)
                                  if c not in manual]
                for c in cands:
                    if bfb.sky_ok(kind, c, y):
                        years[y] = c
                        break
        out[r.city + "|" + r.state] = years
    return out


def classify_detail(args):
    row, code_by_year = args
    tf = TimezoneFinder()
    tz = ZoneInfo(tf.timezone_at(lat=row["lat"], lng=row["lon"]) or "UTC")
    obs = Observer(row["lat"], row["lon"])
    per_day = defaultdict(list)
    for year in YEARS:
        kind = "lite" if year in bfb.YEARS_LITE else "full"
        code = code_by_year.get(year)
        if not code:
            continue
        for dt, sky in bfb.sky_observations(kind, code, year):
            if elevation(obs, dt) <= 0:
                continue
            local = dt.astimezone(tz).date()
            if local.month == 2 and local.day == 29:
                continue
            if not (1991 <= local.year <= 2020):
                continue
            per_day[local].append(bfb.TENTHS[sky])
    ghcn = bfb.parse_ghcn(bfb.DATA / "ghcn" / f"{row['ghcn_id']}.dly")
    # counts[(year, month)][bucket], classified[(year, month)]
    counts = defaultdict(Counter)
    classified = Counter()
    for d, vals in per_day.items():
        if len(vals) < bfb.MIN_DAYLIGHT_OBS:
            continue
        precip = ghcn.get(d, {})
        if "PRCP" not in precip:
            continue
        mean = sum(vals) / len(vals)
        sky = "blue" if mean <= 3 else "partly" if mean <= 7 else "overcast"
        snow = precip.get("SNOW", 0)
        if snow >= 3:
            bucket = "snow"
        elif precip["PRCP"] >= 3:
            bucket = "rain"
        elif sky == "overcast":
            bucket = "dry_overcast"
        elif sky == "partly":
            bucket = "partly"
        else:
            bucket = "blue"
        counts[(d.year, d.month)][bucket] += 1
        classified[(d.year, d.month)] += 1

    def scaled(counter, n_classified, target_days):
        if not n_classified:
            return [0.0] * 5
        return [round(counter[b] / n_classified * target_days, 1) for b in BUCKETS]

    monthly = []
    for m in range(1, 13):
        c = Counter()
        n = 0
        for y in YEARS:
            c.update(counts[(y, m)])
            n += classified[(y, m)]
        monthly.append(scaled(c, n, MONTH_DAYS[m - 1]))
    yearly, heat, year_cov = [], [], []
    for y in YEARS:
        c = Counter()
        n = 0
        for m in range(1, 13):
            c.update(counts[(y, m)])
            n += classified[(y, m)]
        year_cov.append(round(n / 365, 3))
        row_y = scaled(c, n, 365)
        yearly.append(row_y + [round(row_y[0] + row_y[1] + row_y[2], 1)])
        heat_row = []
        for m in range(1, 13):
            n_m = classified[(y, m)]
            if n_m < 10:
                heat_row.append(-1)
            else:
                gray = sum(counts[(y, m)][b] for b in BUCKETS[:3])
                heat_row.append(round(gray / n_m * MONTH_DAYS[m - 1], 1))
        heat.append(heat_row)
    # Years with no classified days (missing station-year, e.g. Williston
    # 2020) get the city's average annual pattern so replay/line stay
    # defined; yc=0 flags them in the UI.
    annual_avg = [sum(monthly[m][b] for m in range(12)) for b in range(5)]
    norm = 365 / sum(annual_avg)
    annual_avg = [round(v * norm, 1) for v in annual_avg]
    for i in range(30):
        if year_cov[i] == 0:
            yearly[i] = annual_avg + [round(sum(annual_avg[:3]), 1)]
    return row["city"] + ", " + row["state"], {"m": monthly, "y": yearly, "h": heat, "yc": year_cov}


def main():
    import pandas as pd
    df = pd.read_csv(SRC / "station-map.csv", dtype={"wban": str, "usaf": str})
    df["wban"] = df.wban.str.zfill(5)
    df["usaf"] = df.usaf.str.zfill(6)
    df["primary_code"] = df.usaf + "-" + df.wban
    only = sys.argv[1] if len(sys.argv) > 1 else None
    chunk = None
    if only and only.startswith("chunk"):
        i, n = map(int, only[5:].split("/"))
        chunk = (i, n)
        df = df.iloc[i::n]
        only = None
    elif only:
        df = df[df.city == only]
    codes = code_by_year_all(df)
    tasks = [(r.to_dict(), codes[r.city + "|" + r.state]) for _, r in df.iterrows()]
    print(f"classifying {len(tasks)} cities", flush=True)
    with concurrent.futures.ProcessPoolExecutor(max_workers=4) as ex:
        results = dict(ex.map(classify_detail, tasks))
    print(f"done {len(results)}", flush=True)

    # Validation vs published five-bucket CSV
    pub = pd.read_csv(REPO / "src/gray_sky_mcp/data/gray-sky-five-bucket.csv")
    worst = 0.0
    for _, r in pub.iterrows():
        key = r.city + ", " + r.state
        if key not in results:
            continue
        d = results[key]
        for m in range(12):
            s = sum(d["m"][m])
            assert abs(s - MONTH_DAYS[m]) < 0.6, (key, m, s)
        for yi in range(30):
            s = sum(d["y"][yi][:5])
            assert abs(s - 365) < 0.6, (key, 1991 + yi, s)
        avg_total = sum(y[5] for y in d["y"]) / 30
        worst = max(worst, abs(avg_total - r.total_gray))
    print(f"validation ok; worst |yearly-avg total_gray - published| = {worst:.2f} days")

    if only:
        print(json.dumps(results, indent=1)[:1200])
        return
    if chunk:
        out = pathlib.Path(f"/tmp/monthly-yearly-chunk{chunk[0]}.json")
        out.write_text(json.dumps(results, separators=(",", ":")), encoding="utf-8")
        print(f"wrote {out} ({len(results)} cities)")
        return
    out = REPO / "src/gray_sky_mcp/data/monthly-yearly.json"
    out.write_text(json.dumps(results, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
