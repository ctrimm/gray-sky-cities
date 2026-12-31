#!/usr/bin/env python3
"""Forecast 2021-2052 gray-sky buckets with Google TimesFM 2.5 (200M, PyTorch).

Inputs are the 1991-2020 yearly five-bucket series and monthly total-gray
series in src/gray_sky_mcp/data/monthly-yearly.json. These are statistical
extrapolations of station records, NOT physical climate projections: no
emissions scenarios, no physics. Output: forecast.json next to the input
data, consumed by scripts/build_future.py and the MCP server.

Requires the timesfm package + torch (CPU is fine) and the checkpoint
google/timesfm-2.5-200m-pytorch. Point TIMESFM_CKPT at a local checkpoint
directory to avoid a Hub download.
"""
import csv
import json
import math
import os
import pathlib
import statistics
import sys

import numpy as np

REPO = pathlib.Path(__file__).resolve().parent.parent
DATA = REPO / "src/gray_sky_mcp/data"
CKPT = os.environ.get("TIMESFM_CKPT", "google/timesfm-2.5-200m-pytorch")
BUCKETS = ["snow", "rain", "dry", "partly", "blue"]
MONTH_DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
HORIZON = 32  # 2021..2052
QIDX = {0.1: 1, 0.25: None, 0.5: 5, 0.75: None, 0.9: 9}  # filled below


def slugify(city, state):
    import re
    base = re.sub(r"[^a-z0-9]+", "-", city.lower()).strip("-")
    return f"{base}-{'dc' if state == 'D.C.' else state.lower()}"


def q5(quant_row):
    """TimesFM quantile output row -> [p10, p25, p50, p75, p90].

    Output columns are [mean, q10, q20, ..., q90]; p25/p75 interpolate
    between the deciles.
    """
    q = quant_row
    return [float(q[1]), float((q[2] + q[3]) / 2), float(q[5]),
            float((q[7] + q[8]) / 2), float(q[9])]


def p_above(qs, x):
    """Approx P(value > x) from [p10,p25,p50,p75,p90] via interpolation."""
    levels = [0.10, 0.25, 0.50, 0.75, 0.90]
    if x <= qs[0]:
        return 0.95
    if x >= qs[-1]:
        return 0.05
    for i in range(4):
        if qs[i] <= x <= qs[i + 1]:
            span = qs[i + 1] - qs[i]
            t = 0.0 if span == 0 else (x - qs[i]) / span
            return round(1 - (levels[i] + t * (levels[i + 1] - levels[i])), 3)
    return 0.5


def main():
    import timesfm
    import torch
    torch.set_num_threads(max(1, (os.cpu_count() or 4) - 1))

    monthly = json.loads((DATA / "monthly-yearly.json").read_text())
    with open(DATA / "gray-sky-five-bucket.csv", newline="") as f:
        fb = list(csv.DictReader(f))
    fb.sort(key=lambda r: float(r["total_gray"]))

    model = timesfm.TimesFM_2p5_200M_torch.from_pretrained(CKPT)
    model.compile(timesfm.ForecastConfig(
        max_context=512, max_horizon=384, normalize_inputs=True,
        use_continuous_quantile_head=True, force_flip_invariance=True,
        infer_is_positive=True, fix_quantile_crossing=True))

    def run(series_list, horizon, batch=64):
        points, quants = [], []
        for i in range(0, len(series_list), batch):
            chunk = [np.asarray(s, dtype=float) for s in series_list[i:i + batch]]
            p, q = model.forecast(horizon=horizon, inputs=chunk)
            points.append(np.asarray(p))
            quants.append(np.asarray(q))
            print(f"  {min(i + batch, len(series_list))}/{len(series_list)}",
                  file=sys.stderr)
        return np.concatenate(points), np.concatenate(quants)

    keys = [f'{r["city"]}, {r["state"]}' for r in fb]

    # Yearly total gray (primary trajectory + intervals).
    print("yearly total_gray", file=sys.stderr)
    total_series = [[row[5] for row in monthly[k]["y"]] for k in keys]
    _, total_q = run(total_series, HORIZON)

    # Yearly buckets (composition at horizons).
    print("yearly buckets", file=sys.stderr)
    bucket_series, bucket_owner = [], []
    for ci, k in enumerate(keys):
        for b in range(5):
            bucket_series.append([row[b] for row in monthly[k]["y"]])
            bucket_owner.append((ci, b))
    bucket_p, _ = run(bucket_series, HORIZON)

    # Monthly total gray (seasonal shape at horizons + annual cross-check).
    print("monthly total_gray", file=sys.stderr)
    monthly_series = [[v for year in monthly[k]["h"] for v in year] for k in keys]
    _, monthly_q = run(monthly_series, 384, batch=32)

    cities = {}
    for ci, r in enumerate(fb):
        k = keys[ci]
        obs_total = float(r["total_gray"])
        obs_y = [round(row[5], 1) for row in monthly[k]["y"]]
        fc_y = []
        for yi in range(HORIZON):
            qs = [min(365.0, max(0.0, v)) for v in q5(total_q[ci, yi])]
            qs = sorted(qs)
            fc_y.append([round(v, 1) for v in qs])
        horizons = {}
        for label, yi in (("2032", 11), ("2052", 31)):
            raw = []
            for b in range(5):
                bi = bucket_owner.index((ci, b))
                raw.append(max(0.0, float(bucket_p[bi, yi, 0])
                               if bucket_p.ndim == 3 else float(bucket_p[bi, yi])))
            # Anchor composition to the total-gray median: gray buckets
            # (snow+rain+dry) scale to p50 total, partly+blue fill the rest
            # in their forecast proportions, so buckets sum to 365 and the
            # gray block matches the headline trajectory.
            p50 = fc_y[yi][2]
            gray_raw = sum(raw[:3]) or 1.0
            rest_raw = sum(raw[3:]) or 1.0
            buckets = [v * p50 / gray_raw for v in raw[:3]] + \
                      [v * (365 - p50) / rest_raw for v in raw[3:]]
            horizons[label] = {
                "q": fc_y[yi],
                "b": [round(v, 1) for v in buckets],
                "p_grayer": p_above(fc_y[yi], obs_total),
            }
        # Monthly gray share at horizons from the monthly model.
        m_obs = []
        for mi in range(12):
            gray = sum(monthly[k]["m"][mi][:3])
            m_obs.append(round(gray / MONTH_DAYS[mi] * 100, 1))
        m_h = {}
        for label, year_off in (("2032", 11), ("2052", 31)):
            rows = []
            for mi in range(12):
                qs = q5(monthly_q[ci, year_off * 12 + mi])
                rows.append([round(min(100.0, max(0.0, qs[0] / MONTH_DAYS[mi] * 100)), 1),
                             round(min(100.0, max(0.0, qs[2] / MONTH_DAYS[mi] * 100)), 1),
                             round(min(100.0, max(0.0, qs[4] / MONTH_DAYS[mi] * 100)), 1)])
            m_h[label] = rows
        # Annual cross-check: monthly model summed over 2032 / 2052.
        cross = {}
        for label, year_off in (("2032", 11), ("2052", 31)):
            cross[label] = round(sum(
                q5(monthly_q[ci, year_off * 12 + mi])[2] for mi in range(12)), 1)
        cities[slugify(r["city"], r["state"])] = {
            "city": r["city"], "state": r["state"], "tier": r["tier"],
            "pop": int(r["pop"]), "lat": float(r["lat"]), "lon": float(r["lon"]),
            "station": r["station"], "cov": float(r["coverage"]),
            "obs": {"total": obs_total, "rank": ci + 1,
                    "sd": round(statistics.pstdev(obs_y), 1),
                    "b": [float(r[c]) for c in
                          ("snow", "rain", "dry_overcast", "partly", "blue")]},
            "f2032": horizons["2032"], "f2052": horizons["2052"],
            "obs_y": obs_y, "fc_y": fc_y,
            "m_obs": m_obs, "m_2032": m_h["2032"], "m_2052": m_h["2052"],
            "monthly_model_annual": cross,
        }

    for label in ("2032", "2052"):
        ranked = sorted(cities.values(), key=lambda c: c[f"f{label}"]["q"][2])
        for i, c in enumerate(ranked):
            c[f"f{label}"]["rank"] = i + 1

    out = {
        "model": "Google TimesFM 2.5 200M (PyTorch), checkpoint "
                 "google/timesfm-2.5-200m-pytorch",
        "generated": "2026-12-31",
        "method": "Yearly five-bucket and total-gray series (1991-2020, 30 "
                  "points) plus monthly total-gray series (360 points) per "
                  "city, forecast 2021-2052 with quantile outputs. Bucket "
                  "composition is anchored to the total-gray median and "
                  "renormalized to sum to 365. Statistical extrapolation, "
                  "not a physical climate projection.",
        "cities": cities,
    }
    dest = DATA / "forecast.json"
    dest.write_text(json.dumps(out, separators=(",", ":")))
    print(f"wrote {dest} ({dest.stat().st_size} bytes, {len(cities)} cities)")
    for slug in ("pittsburgh-pa", "seattle-wa", "phoenix-az", "yuma-az",
                 "hilo-hi", "syracuse-ny"):
        c = cities[slug]
        print(slug, "obs", c["obs"]["total"], "2032", c["f2032"]["q"],
              "2052", c["f2052"]["q"], "monthly-xcheck", c["monthly_model_annual"])


if __name__ == "__main__":
    main()
