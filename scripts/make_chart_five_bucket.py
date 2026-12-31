#!/usr/bin/env python3
"""Stacked five-bucket chart: least 8 + most 8 total-gray cities per tier."""
import pathlib

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

BASE = pathlib.Path.home() / "workspace/gray-sky-cities"
df = pd.read_csv(BASE / "gray-sky-five-bucket.csv")

BUCKETS = [
    ("blue", "Blue/clear", "#2f7fc4"),
    ("partly", "Partly cloudy", "#b9d6ea"),
    ("dry_overcast", "Dry overcast", "#5b6670"),
    ("rain", "Rain", "#2e8b6e"),
    ("snow", "Snow", "#d9e6f2"),
]
TITLES = {
    "small": "Small cities (25,000-99,999): least total gray at top, most at bottom",
    "mid": "Mid-size cities (100,000-499,999): least total gray at top, most at bottom",
    "large": "Large cities (500,000+): least total gray at top, most at bottom",
}

fig, axes = plt.subplots(3, 1, figsize=(13, 15), sharex=True)
fig.patch.set_facecolor("white")
for ax, tier in zip(axes, ["small", "mid", "large"]):
    sub = df[df.tier == tier].sort_values("rank_least_total_gray")
    show = pd.concat([sub.head(8), sub.tail(8)])
    y = range(len(show))
    left = pd.Series(0.0, index=show.index)
    for col, label, color in BUCKETS:
        ax.barh(y, show[col], left=left, color=color, label=label,
                edgecolor="white", linewidth=0.4)
        left = left + show[col]
    labels = [f"{r.city}, {r.state}  ({r.total_gray:.0f} gray)" for r in show.itertuples()]
    ax.set_yticks(list(y), labels, fontsize=9)
    ax.invert_yaxis()
    ax.set_title(TITLES[tier], loc="left", fontsize=12, fontweight="bold")
    ax.set_xlim(0, 365)
    ax.grid(axis="x", alpha=0.25)
    ax.set_axisbelow(True)
    for spine in ["top", "right"]:
        ax.spines[spine].set_visible(False)
    ax.axhline(7.5, color="#333333", linewidth=0.8, alpha=0.5)
axes[-1].set_xlabel(
    "Average days per year, 1991-2020 (five mutually exclusive buckets sum to 365; "
    "total gray = snow + rain + dry overcast)")
handles, labels = axes[0].get_legend_handles_labels()
fig.legend(handles, labels, loc="upper center", ncol=5, frameon=False,
           bbox_to_anchor=(0.5, 0.995))
fig.suptitle("Gray-sky ranking by city size: five-bucket version", fontsize=17,
             fontweight="bold", y=0.975)
fig.text(0.01, 0.005,
         "Priority classification of daily records, 1991-2020: snow (>=0.1in) > rain (>=0.01in, no measurable snow) "
         "> dry overcast > partly cloudy > blue/clear. Sky from NOAA ISD hourly observations (ISD-lite 1991-2012, "
         "ISD cloud layers 2013-2020), daylight mean sky cover; precipitation from GHCN-Daily. "
         "Only cities with a NOAA CCD station record are ranked; full ranking in gray-sky-five-bucket.csv.",
         fontsize=8, ha="left", va="bottom", wrap=True)
plt.tight_layout(rect=[0, 0.03, 1, 0.96])
out = BASE / "gray-sky-five-bucket.png"
plt.savefig(out, dpi=180, bbox_inches="tight")
print(out)
