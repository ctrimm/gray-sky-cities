#!/usr/bin/env python3
"""Overall all-cities five-bucket chart: every city, least to most total gray.

Reads the bundled five-bucket CSV and writes assets/gray-sky-all-cities.png
(plus a copy in docs/ for the Pages site when docs/ exists).
"""
import pathlib
import shutil

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

REPO = pathlib.Path(__file__).resolve().parent.parent
CSV = REPO / "src/gray_sky_mcp/data/gray-sky-five-bucket.csv"
OUT = REPO / "assets/gray-sky-all-cities.png"

BUCKETS = [
    ("blue", "Blue/clear", "#2f7fc4"),
    ("partly", "Partly cloudy", "#b9d6ea"),
    ("dry_overcast", "Dry overcast", "#5b6670"),
    ("rain", "Rain", "#2e8b6e"),
    ("snow", "Snow", "#d9e6f2"),
]
TIER_TAG = {"small": "S", "mid": "M", "large": "L"}

df = pd.read_csv(CSV).sort_values("total_gray").reset_index(drop=True)
assert len(df) == 190, len(df)
df["overall_rank"] = range(1, len(df) + 1)

fig, ax = plt.subplots(figsize=(13, 50))
fig.patch.set_facecolor("white")
y = range(len(df))
left = pd.Series(0.0, index=df.index)
for col, label, color in BUCKETS:
    ax.barh(y, df[col], left=left, color=color, label=label,
            edgecolor="white", linewidth=0.3, height=0.85)
    left = left + df[col]

def short(city):
    for suffix in [" consolidated government", " metropolitan government",
                   " unified government", " urban county"]:
        city = city.replace(suffix, "")
    return city


labels = [
    f"{r.overall_rank}. {short(r.city)}, {r.state} [{TIER_TAG[r.tier]}]  ({r.total_gray:.0f} gray)"
    for r in df.itertuples()
]
ax.set_yticks(list(y), labels, fontsize=9)
ax.set_ylim(len(df) - 0.3, -0.7)
ax.set_xlim(0, 365)
ax.set_xticks(range(0, 366, 25))
ax.grid(axis="x", alpha=0.25)
ax.set_axisbelow(True)
for spine in ["top", "right"]:
    ax.spines[spine].set_visible(False)
fig.text(0.61, 0.0105, "Average days per year, 1991-2020 (buckets sum to 365; total gray = snow + rain + dry overcast)", fontsize=11, ha="center")
ax.legend(loc="lower center", ncol=5, frameon=False,
          bbox_to_anchor=(0.5, 1.0006), fontsize=12)
fig.text(0.5, 0.9992, "Gray-sky ranking: all 190 cities, least to most total gray",
         fontsize=19, fontweight="bold", ha="center", va="top")
fig.text(
    0.01, 0.001,
    "Priority classification of daily records, 1991-2020: snow (>=0.1in) > rain (>=0.01in, "
    "no measurable snow) > dry overcast > partly cloudy > blue/clear. Sky from NOAA ISD "
    "hourly observations (ISD-lite 1991-2012, ISD cloud layers 2013-2020), daylight mean "
    "sky cover; precipitation from GHCN-Daily. Universe is cities with a NOAA CCD station "
    "record, not literally every U.S. city. [S] small 25k-99,999, [M] mid 100k-499,999, [L] large 500k+ (city-proper population). Full data in gray-sky-five-bucket.csv.",
    fontsize=9, ha="left", va="bottom", wrap=True,
)
fig.subplots_adjust(left=0.235, right=0.985, top=0.988, bottom=0.016)
OUT.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(OUT, dpi=150)
print(f"wrote {OUT}")
docs = REPO / "docs"
if docs.is_dir():
    shutil.copy(OUT, docs / OUT.name)
    print(f"copied to {docs / OUT.name}")
