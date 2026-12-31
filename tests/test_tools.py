import pytest

from gray_sky_mcp.data import get_dataset

db = get_dataset()


def test_loader_190_rows_both_datasets():
    assert len(db.ccd_rows) == 190
    assert len(db.five_rows) == 190
    tiers = {}
    for r in db.five_rows:
        tiers[r["tier"]] = tiers.get(r["tier"], 0) + 1
    assert tiers == {"small": 63, "mid": 91, "large": 36}


def test_five_bucket_sums_to_365():
    for r in db.five_rows:
        total = r["snow"] + r["rain"] + r["dry_overcast"] + r["partly"] + r["blue"]
        assert abs(total - 365) <= 1.0, (r["city"], total)
        assert abs(r["total_gray"] - (r["snow"] + r["rain"] + r["dry_overcast"])) <= 0.2


def test_ranks_monotonic_within_tier():
    for tier in ("small", "mid", "large"):
        rows = sorted(
            (r for r in db.five_rows if r["tier"] == tier),
            key=lambda r: r["rank_least_total_gray"],
        )
        grays = [r["total_gray"] for r in rows]
        assert grays == sorted(grays)
        assert [r["rank_least_total_gray"] for r in rows] == list(
            range(1, len(rows) + 1)
        )


def test_get_city_pittsburgh():
    rec = db.get_city("Pittsburgh")
    assert rec["state"] == "PA"
    assert rec["tier"] == "mid"
    assert rec["ccd"]["overcast_cloudy_days"] == 203
    assert rec["five_bucket"]["bucket_sum"] == pytest.approx(365, abs=1)


def test_get_city_ambiguous_portland():
    rec = db.get_city("Portland")
    assert rec.get("ambiguous") is True
    states = {m["state"] for m in rec["matches"]}
    assert states == {"OR", "ME"}
    assert db.get_city("Portland", "OR")["state"] == "OR"
    assert db.get_city("Portland, ME")["state"] == "ME"


def test_get_city_unknown_returns_close_matches():
    rec = db.get_city("Pittsburg")
    assert "error" in rec
    assert any("Pittsburgh" in m for m in rec["close_matches"])


def test_rank_cities_large_least_gray():
    out = db.rank_cities(tier="large", order="least", limit=5)
    assert out["count"] == 5
    grays = [c["total_gray_days"] for c in out["cities"]]
    assert grays == sorted(grays)
    assert all(c["tier"] == "large" for c in out["cities"])


def test_rank_cities_ccd_overcast_and_metric_guard():
    out = db.rank_cities(dataset="ccd", metric="overcast", order="most", limit=3)
    assert out["cities"][0]["city"] == "Juneau"
    bad = db.rank_cities(dataset="ccd", metric="total_gray")
    assert "error" in bad


def test_rank_limit_capped():
    out = db.rank_cities(limit=500)
    assert out["count"] <= 50


def test_compare_cities():
    out = db.compare_cities(["Pittsburgh", "Seattle", "Phoenix"])
    assert [c["city"] for c in out["cities"]] == ["Pittsburgh", "Seattle", "Phoenix"]
    assert "error" in db.compare_cities(["Pittsburgh"])
    assert "error" in db.compare_cities(["X"] * 11)


def test_find_cities_filters():
    out = db.find_cities(tier="mid", max_snow_days=1, min_blue_days=100, limit=10)
    assert out["matched"] >= out["count"] >= 1
    for c in out["cities"]:
        assert c["tier"] == "mid"
        assert c["snow_days"] <= 1
        assert c["blue_clear_days"] >= 100


def test_get_city_detail_seasonal():
    rec = db.get_city("Pittsburgh", detail=True)
    seasonal = rec["seasonal"]
    assert len(seasonal["monthly_average_days"]) == 12
    jan = seasonal["monthly_average_days"][0]
    assert abs(sum(v for k, v in jan.items() if k != "month") - 31) < 0.6
    assert len(seasonal["yearly"]) == 30
    assert seasonal["yearly"][0]["year"] == 1991
    for y in seasonal["yearly"]:
        total = sum(y[k] for k in ("snow_days", "rain_days", "dry_overcast_days",
                                   "partly_cloudy_days", "blue_clear_days"))
        assert abs(total - 365) < 0.6
    assert len(seasonal["month_year_gray_days"]) == 30
    assert all(len(row) == 12 for row in seasonal["month_year_gray_days"])
    # Pittsburgh winter is much grayer than early fall
    sep = seasonal["monthly_average_days"][8]
    jan_gray = jan["snow_days"] + jan["rain_days"] + jan["dry_overcast_days"]
    sep_gray = sep["snow_days"] + sep["rain_days"] + sep["dry_overcast_days"]
    assert jan_gray > sep_gray + 5


def test_get_city_detail_includes_forecast():
    from gray_sky_mcp.data import get_dataset
    rec = get_dataset().get_city("Pittsburgh", "PA", detail=True)
    fc = rec["forecast_2032_2052"]
    assert "TimesFM" in fc["model"]
    for label in ("2032", "2052"):
        q = fc[label]["total_gray_quantiles_p10_p25_p50_p75_p90"]
        assert len(q) == 5 and q == sorted(q)
        assert abs(sum(fc[label]["bucket_median_days"].values()) - 365) < 1.0
