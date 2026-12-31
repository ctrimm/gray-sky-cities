import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path

base = Path.home() / 'workspace/gray-sky-cities'
df = pd.read_csv(base / 'gray-sky-rankings.csv')

fig, axes = plt.subplots(3, 1, figsize=(13, 15), sharex=True)
fig.patch.set_facecolor('white')
colors = {'blue': '#2f7fc4', 'partly': '#b9d6ea', 'overcast': '#5b6670'}
titles = {
    'small': 'Small cities (25,000-99,999): least gray at top, most gray at bottom',
    'mid': 'Mid-size cities (100,000-499,999): least gray at top, most gray at bottom',
    'large': 'Large cities (500,000+): least gray at top, most gray at bottom',
}
for ax, tier in zip(axes, ['small', 'mid', 'large']):
    sub = df[df.tier == tier].sort_values('rank_least_gray')
    show = pd.concat([sub.head(8), sub.tail(8)])
    # plot most-gray at bottom: reverse so least is top after invert
    y = range(len(show))
    ax.barh(y, show.blue_clear_days, color=colors['blue'], label='Blue/clear')
    ax.barh(y, show.partly_cloudy_days, left=show.blue_clear_days, color=colors['partly'], label='Partly cloudy')
    ax.barh(y, show.overcast_cloudy_days, left=show.blue_clear_days + show.partly_cloudy_days,
            color=colors['overcast'], label='Overcast/cloudy')
    labels = [f"{r.city}, {r.state}  ({int(r.overcast_cloudy_days)} gray)" for r in show.itertuples()]
    ax.set_yticks(list(y), labels, fontsize=9)
    ax.invert_yaxis()
    ax.set_title(titles[tier], loc='left', fontsize=12, fontweight='bold')
    ax.set_xlim(0, 365)
    ax.grid(axis='x', alpha=0.25)
    ax.set_axisbelow(True)
    for spine in ['top', 'right']:
        ax.spines[spine].set_visible(False)
    # separator between least 8 and most 8
    ax.axhline(7.5, color='#333333', linewidth=0.8, alpha=0.5)
axes[-1].set_xlabel('Average days per year in sky ledger (clear + partly cloudy + cloudy ≈ 365; rain/snow overlap and are in the CSV)')
handles, labels = axes[0].get_legend_handles_labels()
fig.legend(handles, labels, loc='upper center', ncol=3, frameon=False, bbox_to_anchor=(0.5, 0.995))
fig.suptitle('Gray-sky ranking by city size', fontsize=17, fontweight='bold', y=0.975)
fig.text(0.01, 0.005,
         'Sky: NOAA Comparative Climatic Data through 2023, daylight sky cover. Clear 0-3/10, partly 4-7/10, cloudy 8-10/10. '
         'Population tiers: Census Vintage 2025 incorporated-place estimates (Hilo/Kahului CDPs: 2020 Census). '
         'Only cities with a NOAA CCD station record are ranked; full ranking and rain/snow overlay are in gray-sky-rankings.csv.',
         fontsize=8, ha='left', va='bottom', wrap=True)
plt.tight_layout(rect=[0, 0.03, 1, 0.96])
out = base / 'gray-sky-rankings.png'
plt.savefig(out, dpi=180, bbox_inches='tight')
print(out)
