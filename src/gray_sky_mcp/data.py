"""In-memory dataset loading and lookup logic.

Both CSVs are bundled as package data and parsed once at import time.
All lookups are pure in-memory operations; there is no network access
and no database.
"""

from __future__ import annotations

import csv
import difflib
import io
import json
from importlib import resources
from typing import Any

TIERS = ("small", "mid", "large")
DATASETS = ("five_bucket", "ccd")
METRICS = ("total_gray", "overcast", "blue", "partly", "rain", "snow")

# metric name -> column, per dataset
_METRIC_COLUMNS: dict[str, dict[str, str]] = {
    "five_bucket": {
        "total_gray": "total_gray",
        "overcast": "dry_overcast",
        "blue": "blue",
        "partly": "partly",
        "rain": "rain",
        "snow": "snow",
    },
    "ccd": {
        "overcast": "overcast_cloudy_days",
        "blue": "blue_clear_days",
        "partly": "partly_cloudy_days",
        "rain": "rain_days_no_measurable_snow_1991_2020",
        "snow": "snow_days_1991_2020",
    },
}


def _num(value: str) -> Any:
    """Convert a CSV cell to int/float when it looks numeric."""
    if value is None or value == "":
        return None
    try:
        return int(value)
    except ValueError:
        try:
            return float(value)
        except ValueError:
            return value


def _load_csv(name: str) -> list[dict[str, Any]]:
    text = resources.files("gray_sky_mcp").joinpath("data", name).read_text(
        encoding="utf-8"
    )
    return [
        {k: _num(v) for k, v in row.items()}
        for row in csv.DictReader(io.StringIO(text))
    ]


def _key(row: dict[str, Any]) -> tuple[str, str]:
    return (str(row["city"]).strip().lower(), str(row["state"]).strip().upper())


class Dataset:
    """Merged view of the CCD two-ledger table and the five-bucket table."""

    def __init__(self) -> None:
        self.ccd_rows = _load_csv("gray-sky-rankings.csv")
        self.five_rows = _load_csv("gray-sky-five-bucket.csv")
        self.ccd_by_key = {_key(r): r for r in self.ccd_rows}
        self.five_by_key = {_key(r): r for r in self.five_rows}
        keys = sorted(set(self.ccd_by_key) | set(self.five_by_key))
        self.keys = keys
        self._monthly_yearly: dict[str, Any] | None = None
        self._forecast: dict[str, Any] | None = None

    @property
    def monthly_yearly(self) -> dict[str, Any]:
        if self._monthly_yearly is None:
            text = resources.files("gray_sky_mcp").joinpath(
                "data", "monthly-yearly.json").read_text(encoding="utf-8")
            self._monthly_yearly = json.loads(text)
        return self._monthly_yearly

    @property
    def forecast(self) -> dict[str, Any]:
        if self._forecast is None:
            text = resources.files("gray_sky_mcp").joinpath(
                "data", "forecast.json").read_text(encoding="utf-8")
            self._forecast = json.loads(text)
        return self._forecast

    def _forecast_record(self, base: dict[str, Any]) -> dict[str, Any]:
        """2032/2052 TimesFM extrapolation summary for one city.

        Statistical extrapolation of 1991-2020 station records, not a
        physical climate projection; intervals are the honest answer.
        """
        import re
        city = str(base.get("city", ""))
        state = str(base.get("state", ""))
        slug = re.sub(r"[^a-z0-9]+", "-", city.lower()).strip("-") + "-" + (
            "dc" if state == "D.C." else state.lower())
        c = self.forecast.get("cities", {}).get(slug)
        if not c:
            return {"error": "no forecast data for this city"}
        buckets = ["snow_days", "rain_days", "dry_overcast_days",
                   "partly_cloudy_days", "blue_clear_days"]
        out: dict[str, Any] = {
            "model": self.forecast.get("model"),
            "caveat": "Statistical extrapolation, not a climate model. "
                      "80% intervals crossing the 1991-2020 average mean "
                      "no statistically distinct shift.",
            "observed_total_gray_days": c["obs"]["total"],
        }
        for label in ("2032", "2052"):
            f = c[f"f{label}"]
            out[label] = {
                "total_gray_quantiles_p10_p25_p50_p75_p90": f["q"],
                "median_shift_days": round(f["q"][2] - c["obs"]["total"], 1),
                "p_grayer_than_1991_2020_average": f["p_grayer"],
                "rank_least_gray_of_190": f["rank"],
                "bucket_median_days": dict(zip(buckets, f["b"])),
            }
        return out

    # -- row shaping -----------------------------------------------------
    def city_record(self, key: tuple[str, str], detail: bool = False) -> dict[str, Any]:
        ccd = self.ccd_by_key.get(key, {})
        five = self.five_by_key.get(key, {})
        base = five or ccd
        record: dict[str, Any] = {
            "city": base.get("city"),
            "state": base.get("state"),
            "tier": base.get("tier"),
            "population": base.get("pop"),
            "station": base.get("station"),
            "ghcn_id": base.get("ghcn_id"),
        }
        if five:
            record["five_bucket"] = {
                "rank_least_total_gray_in_tier": five.get("rank_least_total_gray"),
                "snow_days": five.get("snow"),
                "rain_days": five.get("rain"),
                "dry_overcast_days": five.get("dry_overcast"),
                "partly_cloudy_days": five.get("partly"),
                "blue_clear_days": five.get("blue"),
                "total_gray_days": five.get("total_gray"),
                "bucket_sum": five.get("bucket_sum"),
                "classified_day_coverage": five.get("coverage"),
                "classified_days": five.get("classified_days"),
                "successor_note": five.get("successor_note") or None,
            }
        if ccd:
            record["ccd"] = {
                "rank_least_gray_in_tier": ccd.get("rank_least_gray"),
                "blue_clear_days": ccd.get("blue_clear_days"),
                "partly_cloudy_days": ccd.get("partly_cloudy_days"),
                "overcast_cloudy_days": ccd.get("overcast_cloudy_days"),
                "sky_total": ccd.get("sky_total"),
                "rain_days_1991_2020": ccd.get(
                    "rain_days_no_measurable_snow_1991_2020"
                ),
                "snow_days_1991_2020": ccd.get("snow_days_1991_2020"),
                "cloud_record_years": ccd.get("cloud_record_years"),
                "prcp_coverage_1991_2020": ccd.get("prcp_coverage_1991_2020"),
                "snow_coverage_1991_2020": ccd.get("snow_coverage_1991_2020"),
            }
        if detail:
            record["seasonal"] = self._seasonal(base)
            record["forecast_2032_2052"] = self._forecast_record(base)
        return record

    def _seasonal(self, base: dict[str, Any]) -> dict[str, Any]:
        """Monthly averages, yearly series, and month-year gray heatmap data
        from the same 1991-2020 daily five-bucket classification."""
        raw = self.monthly_yearly.get(f"{base.get('city')}, {base.get('state')}")
        if not raw:
            return {"error": "no monthly/yearly data for this city"}
        months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                  "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        buckets = ["snow_days", "rain_days", "dry_overcast_days",
                   "partly_cloudy_days", "blue_clear_days"]
        return {
            "monthly_average_days": [
                {"month": months[i], **dict(zip(buckets, m))}
                for i, m in enumerate(raw["m"])],
            "yearly": [
                {"year": 1991 + i, **dict(zip(buckets, y[:5])),
                 "total_gray_days": y[5],
                 "classified_day_coverage": raw["yc"][i]}
                for i, y in enumerate(raw["y"])],
            "month_year_gray_days": raw["h"],
            "month_year_note": "30 rows (1991-2020) x 12 months; gray days "
                               "scaled to month length; -1 = fewer than 10 "
                               "classified days that month",
        }

    def summary_row(
        self, key: tuple[str, str], dataset: str, metric: str
    ) -> dict[str, Any]:
        col = _METRIC_COLUMNS[dataset][metric]
        rows = self.five_by_key if dataset == "five_bucket" else self.ccd_by_key
        row = rows[key]
        out: dict[str, Any] = {
            "city": row.get("city"),
            "state": row.get("state"),
            "tier": row.get("tier"),
            "population": row.get("pop"),
            metric: row.get(col),
        }
        if dataset == "five_bucket":
            out.update(
                snow_days=row.get("snow"),
                rain_days=row.get("rain"),
                dry_overcast_days=row.get("dry_overcast"),
                partly_cloudy_days=row.get("partly"),
                blue_clear_days=row.get("blue"),
                total_gray_days=row.get("total_gray"),
                rank_least_total_gray_in_tier=row.get("rank_least_total_gray"),
                classified_day_coverage=row.get("coverage"),
            )
        else:
            out.update(
                blue_clear_days=row.get("blue_clear_days"),
                partly_cloudy_days=row.get("partly_cloudy_days"),
                overcast_cloudy_days=row.get("overcast_cloudy_days"),
                rain_days_1991_2020=row.get(
                    "rain_days_no_measurable_snow_1991_2020"
                ),
                snow_days_1991_2020=row.get("snow_days_1991_2020"),
                rank_least_gray_in_tier=row.get("rank_least_gray"),
                cloud_record_years=row.get("cloud_record_years"),
            )
        return out

    # -- lookup ----------------------------------------------------------
    def resolve(
        self, city: str, state: str | None = None
    ) -> dict[str, Any]:
        """Resolve a city query.

        Returns {"status": "ok", "key": ...},
        {"status": "ambiguous", "matches": [records...]}, or
        {"status": "not_found", "close_matches": ["City, ST", ...]}.
        """
        q = city.strip().lower()
        st = state.strip().upper() if state else None
        # Allow "Portland, OR" in the city argument.
        if st is None and "," in q:
            name, _, tail = q.rpartition(",")
            if len(tail.strip()) == 2:
                q, st = name.strip(), tail.strip().upper()

        exact = [k for k in self.keys if k[0] == q and (st is None or k[1] == st)]
        if len(exact) == 1:
            return {"status": "ok", "key": exact[0]}
        if len(exact) > 1:
            return {
                "status": "ambiguous",
                "matches": [self.city_record(k) for k in exact],
                "note": "Multiple cities share this name; pass state to pick one.",
            }
        labels = [f"{k[0].title()}, {k[1]}" for k in self.keys]
        close = difflib.get_close_matches(q.title(), [k[0].title() for k in self.keys], n=8, cutoff=0.6)
        close_labels = sorted(
            {lbl for lbl in labels if lbl.rsplit(",", 1)[0] in close}
        )
        # Substring fallback, e.g. "york" -> New York.
        if not close_labels:
            close_labels = [lbl for lbl in labels if q in lbl.lower()][:8]
        return {"status": "not_found", "close_matches": close_labels}

    def get_city(self, city: str, state: str | None = None,
                 detail: bool = False) -> dict[str, Any]:
        res = self.resolve(city, state)
        if res["status"] == "ok":
            return self.city_record(res["key"], detail=detail)
        if res["status"] == "ambiguous":
            return {"ambiguous": True, "matches": res["matches"], "note": res["note"]}
        return {
            "error": f"City not found in dataset: {city!r}"
            + (f", {state}" if state else ""),
            "close_matches": res["close_matches"],
            "hint": "Dataset covers 190 cities with NOAA CCD sky-cover stations; "
            "try one of the close matches or use find_cities/rank_cities.",
        }

    # -- ranking / filtering ---------------------------------------------
    def rank_cities(
        self,
        tier: str | None = None,
        dataset: str = "five_bucket",
        metric: str = "total_gray",
        order: str = "least",
        limit: int = 10,
    ) -> dict[str, Any]:
        if tier is not None and tier not in TIERS:
            return {"error": f"tier must be one of {TIERS} or null"}
        if dataset not in DATASETS:
            return {"error": f"dataset must be one of {DATASETS}"}
        if metric not in METRICS:
            return {"error": f"metric must be one of {METRICS}"}
        if metric not in _METRIC_COLUMNS[dataset]:
            return {
                "error": f"metric {metric!r} is not defined for dataset {dataset!r}; "
                "total_gray exists only in the five_bucket dataset. "
                "For ccd, rank by 'overcast'."
            }
        if order not in ("least", "most"):
            return {"error": "order must be 'least' or 'most'"}
        limit = max(1, min(int(limit), 50))
        col = _METRIC_COLUMNS[dataset][metric]
        rows = self.five_rows if dataset == "five_bucket" else self.ccd_rows
        pool = [r for r in rows if tier is None or r["tier"] == tier]
        pool = [r for r in pool if isinstance(r.get(col), (int, float))]
        pool.sort(key=lambda r: r[col], reverse=(order == "most"))
        return {
            "dataset": dataset,
            "metric": metric,
            "order": order,
            "tier": tier,
            "count": min(limit, len(pool)),
            "cities": [
                self.summary_row(_key(r), dataset, metric) for r in pool[:limit]
            ],
        }

    def compare_cities(self, cities: list[str]) -> dict[str, Any]:
        if not (2 <= len(cities) <= 10):
            return {"error": "compare_cities takes 2 to 10 city names"}
        results = []
        for name in cities:
            results.append({"query": name, **self.get_city(name)})
        return {"cities": results}

    def find_cities(
        self,
        tier: str | None = None,
        min_blue_days: float | None = None,
        max_total_gray: float | None = None,
        max_snow_days: float | None = None,
        max_rain_days: float | None = None,
        limit: int = 20,
    ) -> dict[str, Any]:
        if tier is not None and tier not in TIERS:
            return {"error": f"tier must be one of {TIERS} or null"}
        limit = max(1, min(int(limit), 100))
        pool = []
        for r in self.five_rows:
            if tier is not None and r["tier"] != tier:
                continue
            if min_blue_days is not None and not (r["blue"] >= min_blue_days):
                continue
            if max_total_gray is not None and not (r["total_gray"] <= max_total_gray):
                continue
            if max_snow_days is not None and not (r["snow"] <= max_snow_days):
                continue
            if max_rain_days is not None and not (r["rain"] <= max_rain_days):
                continue
            pool.append(r)
        pool.sort(key=lambda r: r["total_gray"])
        return {
            "dataset": "five_bucket",
            "filters": {
                "tier": tier,
                "min_blue_days": min_blue_days,
                "max_total_gray": max_total_gray,
                "max_snow_days": max_snow_days,
                "max_rain_days": max_rain_days,
            },
            "matched": len(pool),
            "count": min(limit, len(pool)),
            "cities": [
                self.summary_row(_key(r), "five_bucket", "total_gray")
                for r in pool[:limit]
            ],
        }


DATASET_INFO: dict[str, Any] = {
    "name": "Gray-sky U.S. city rankings",
    "universe": "190 U.S. cities with a NOAA Comparative Climatic Data (CCD) "
    "sky-cover station record mappable to a single city. Not every U.S. city: "
    "CCD covers major weather observing stations only.",
    "tiers": {
        "small": "25,000-99,999 city-proper population (63 cities)",
        "mid": "100,000-499,999 (91 cities)",
        "large": "500,000 or more (36 cities)",
        "note": "No universal official small/mid/large definition exists; "
        "cutoffs are an explicit analytical choice. Population is Census "
        "Vintage 2025 July 1, 2025 incorporated-place estimates (Hilo and "
        "Kahului, HI are 2020 Census CDPs). City-proper, not metro.",
    },
    "datasets": {
        "five_bucket": {
            "description": "Mutually exclusive daily classification summing to "
            "365 days/year. Priority rule: snow, then rain, then dry overcast, "
            "then partly cloudy, then blue/clear. total_gray = snow + rain + "
            "dry overcast; cities are ranked least-to-most total_gray within tier.",
            "period": "1991-2020, February 29 excluded, counts scaled to a "
            "365-day year by classified-day coverage.",
            "sky_source": "ISD-lite hourly sky-cover codes, daylight hours only "
            "(sun above horizon), daily mean daylight cover: blue/clear <=3/10, "
            "partly >3/10 to <=7/10, overcast >7/10; at least 4 valid daylight "
            "observations per classified day.",
            "precip_source": "GHCN-Daily PRCP/SNOW at the same station. Snow "
            "day: snowfall >=0.1 inch. Rain day: precipitation >=0.01 inch "
            "with snowfall below 0.1 inch. Missing SNOW treated as no "
            "measurable snow (mainly affects warm stations).",
        },
        "ccd": {
            "description": "Two ledgers. Sky ledger (blue/partly/overcast, sums "
            "to ~365 subject to rounding) from NOAA CCD published integer "
            "means over each station's own period of record through 2023. "
            "Precipitation ledger (rain, snow) overlaps the sky ledger and "
            "must not be added to it.",
            "period": "Sky: station-specific period of record through 2023 "
            "(see cloud_record_years). Rain/snow: GHCN-Daily 1991-2020.",
        },
    },
    "exactness_limits": [
        "CCD sky counts are rounded integer means over differing station "
        "periods; 1-2 day rank differences are not exact climate differences.",
        "Airport stations can differ from downtown, especially near coasts, "
        "lakes, and mountains.",
        "Five-bucket 'dry overcast' is a constructed category: overcast days "
        "with measurable rain or snow are counted as rain/snow instead.",
        "Trace precipitation and missing snowfall reports are not fully captured.",
        "City-proper population can misclassify how large a place feels "
        "(e.g. Long Beach is mid-size despite the LA metro).",
    ],
    "sources": [
        {
            "name": "NOAA NCEI Comparative Climatic Data",
            "url": "https://www.ncei.noaa.gov/products/land-based-station/comparative-climatic-data",
        },
        {
            "name": "NOAA NCEI GHCN-Daily documentation",
            "url": "https://www.ncei.noaa.gov/data/daily-summaries/doc/GHCND_documentation.pdf",
        },
        {
            "name": "NOAA ISD-lite (Integrated Surface Database, lite)",
            "url": "https://www.ncei.noaa.gov/data/global-hourly/doc/isd-lite-format-document.pdf",
        },
        {
            "name": "U.S. Census Bureau City and Town Population Totals, Vintage 2025",
            "url": "https://www.census.gov/data/tables/time-series/demo/popest/2020s-total-cities-and-towns.html",
        },
    ],
}

_db: Dataset | None = None


def get_dataset() -> Dataset:
    global _db
    if _db is None:
        _db = Dataset()
    return _db
