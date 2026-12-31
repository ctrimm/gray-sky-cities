"""Gray-sky cities MCP server (stdio transport, read-only).

Run with:  gray-sky-mcp        (console script)
       or:  python -m gray_sky_mcp
       or:  uvx --from . gray-sky-mcp

All data is bundled CSV loaded into memory at startup; every tool is a
pure in-memory lookup with no network access and no writes.
"""

from __future__ import annotations

from importlib import resources
from typing import Annotated, Literal, Optional

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field

from .data import DATASET_INFO, get_dataset

mcp = FastMCP(
    "gray-sky-cities",
    instructions=(
        "Lookups over gray-sky weather rankings for 190 U.S. cities. "
        "Two datasets: 'five_bucket' (mutually exclusive snow/rain/dry "
        "overcast/partly/blue days summing to 365, ranked by total_gray) "
        "and 'ccd' (NOAA sky ledger plus overlapping rain/snow overlay). "
        "Call dataset_info first if definitions or exactness limits matter."
    ),
)

_READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=False)

Tier = Literal["small", "mid", "large"]
DatasetName = Literal["five_bucket", "ccd"]
Metric = Literal["total_gray", "overcast", "blue", "partly", "rain", "snow"]


@mcp.tool(annotations=_READ_ONLY)
def get_city(
    city: Annotated[str, Field(description="City name, e.g. 'Pittsburgh' or 'Portland, OR'")],
    state: Annotated[
        Optional[str],
        Field(description="Two-letter state code; required only for ambiguous names like Portland"),
    ] = None,
    detail: Annotated[
        bool,
        Field(description="Also include seasonal detail: monthly average bucket days, yearly 1991-2020 series, and month-year gray-day grid"),
    ] = False,
) -> dict:
    """Look up one city in both datasets: tier, population, station, ranks,
    five-bucket day counts (sum to 365), CCD sky counts, rain/snow, and
    coverage flags. With detail=true, adds monthly/yearly seasonal data.
    Ambiguous names return all matches; unknown names return close
    matches instead of an error."""
    return get_dataset().get_city(city, state, detail=detail)


@mcp.tool(annotations=_READ_ONLY)
def rank_cities(
    tier: Annotated[Optional[Tier], Field(description="small (25k-99,999), mid (100k-499,999), large (500k+); omit for all tiers")] = None,
    dataset: Annotated[DatasetName, Field(description="five_bucket (sums to 365) or ccd (NOAA sky ledger + precip overlay)")] = "five_bucket",
    metric: Annotated[Metric, Field(description="Day count to rank by. total_gray exists only in five_bucket; ccd gray ranking uses 'overcast'.")] = "total_gray",
    order: Annotated[Literal["least", "most"], Field(description="least = fewest days of the metric first")] = "least",
    limit: Annotated[int, Field(ge=1, le=50, description="Max cities to return (1-50)")] = 10,
) -> dict:
    """Rank cities least-to-most (or most-to-least) by a day-count metric,
    optionally within one population tier."""
    return get_dataset().rank_cities(
        tier=tier, dataset=dataset, metric=metric, order=order, limit=limit
    )


@mcp.tool(annotations=_READ_ONLY)
def compare_cities(
    cities: Annotated[
        list[str],
        Field(min_length=2, max_length=10, description="2-10 city names; include state for ambiguous names, e.g. 'Portland, OR'"),
    ],
) -> dict:
    """Side-by-side five-bucket and CCD profiles for 2-10 cities."""
    return get_dataset().compare_cities(cities)


@mcp.tool(annotations=_READ_ONLY)
def find_cities(
    tier: Annotated[Optional[Tier], Field(description="Restrict to one population tier")] = None,
    min_blue_days: Annotated[Optional[float], Field(ge=0, le=365, description="Minimum blue/clear days per year (five-bucket)")] = None,
    max_total_gray: Annotated[Optional[float], Field(ge=0, le=365, description="Maximum total gray days (snow+rain+dry overcast)")] = None,
    max_snow_days: Annotated[Optional[float], Field(ge=0, le=365, description="Maximum snow days per year")] = None,
    max_rain_days: Annotated[Optional[float], Field(ge=0, le=365, description="Maximum rain days per year")] = None,
    limit: Annotated[int, Field(ge=1, le=100, description="Max cities to return (1-100), sorted least total gray first")] = 20,
) -> dict:
    """Filter cities by five-bucket day-count thresholds, e.g. mid-size
    cities with at most 5 snow days and at least 120 blue days."""
    return get_dataset().find_cities(
        tier=tier,
        min_blue_days=min_blue_days,
        max_total_gray=max_total_gray,
        max_snow_days=max_snow_days,
        max_rain_days=max_rain_days,
        limit=limit,
    )


@mcp.tool(annotations=_READ_ONLY)
def dataset_info() -> dict:
    """Universe, tier cutoffs, periods, bucket definitions, exactness
    limits, and source URLs for both datasets."""
    return DATASET_INFO


@mcp.resource("graysky://methodology", mime_type="text/markdown")
def methodology() -> str:
    """Full methodology: accounting problem, sources, universe/exclusions,
    five-bucket priority rule, and exactness limits."""
    return (
        resources.files("gray_sky_mcp")
        .joinpath("data", "methodology.md")
        .read_text(encoding="utf-8")
    )


@mcp.prompt()
def compare_gray_sky(city_a: str, city_b: str) -> str:
    """Compare two cities' gray-sky profiles using this server's tools."""
    return (
        f"Use the compare_cities tool for {city_a!r} and {city_b!r}, then "
        "compare their five-bucket profiles (snow, rain, dry overcast, "
        "partly, blue, total gray) and CCD overcast counts. Note tier, "
        "population, station, and coverage caveats from dataset_info "
        "before drawing conclusions; do not treat 1-2 day differences as "
        "exact."
    )


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
