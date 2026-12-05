"""Live smoke tests: skipped unless XIPPIOS_LIVE_TESTS=1 (conventions §10).

Each task that sends a request has a live smoke test: ``get_data`` and ``get_world_data`` for
wheat, market year 2023, the first for the United States; ``get_release_dates`` for wheat's
United States 2023 and once more with ``since``; and ``get_time_series`` for corn in the United
States, 2021 to 2023 for production, corn's release list then one call per market year, and
once more for production and exports of 2023. ``get_data`` meets PSD's empty answers and every
country too, for wheat: the United States in market year 1900, which PSD answers with its empty
404, the empty list with the note that names it; Bermuda (``BD``) in 2023, valid codes without
data, the empty list without a note; every country in 2023, rows of more than one country with
a vintage; and the United States in the market year after the newest that the release list
names, one PSD has not released, the empty list without a note, as the note "A market year not
released answers the empty list" of ``docs/upstream/OBSERVED.md`` records for 2027
(https://github.com/xippios/sdk-usda-psd/issues/25). The five list tasks, ``list_commodities``,
``list_countries``, ``list_regions``, ``list_units_of_measure`` and
``list_commodity_attributes``, answer from the packaged lists and send no request, so no live
test calls them: their data is held against upstream by core's nightly comparison of the
packaged lists, which fetches each list of ``LIVE_LISTS`` through its wrapper, one keyed call
each (sdk-core ADR-0055), the signal to run ``/refresh-reference-data``. The tests record what
the series answered and the market year not released that they asked for as test properties
(``--junitxml`` shows them), never a key. Core's
testing plugin prints the run's requests as ``requests sent by the live run: <n>``, the count
in the log of ``live.yml`` that ``/release-prep`` cites; core's response cache answers a second
read of a path within its lifetime, wheat's release list with ``since`` and for its newest
market year, corn's release list and the series' 2023 among them, so the run sends 16
requests, at most 64 attempts with core's four for each: wheat's answers for the United States
in 2023, in 1900 and in the market year after the list's newest, for Bermuda, for every
country and for the world, wheat's release list, corn's release list and its three market
years, and the five packaged lists.
"""

import re
from collections.abc import Callable

import pytest
from xippios.core.testing.live import *  # noqa: F403
from xippios.usda.fas import Gateway

from xippios.usda.psd import api, tasks
from xippios.usda.psd.enums import AttributeId
from xippios.usda.psd.params import ATTRIBUTES, COMMODITIES, COUNTRIES, REGIONS, UNITS

pytestmark = [pytest.mark.live, pytest.mark.anyio]

LIVE_LISTS = {  # each packaged list compared, by its file reference/<name>.json
    "commodities": (COMMODITIES, api.get_commodities),
    "countries": (COUNTRIES, api.get_countries),
    "regions": (REGIONS, api.get_regions),
    "unitsOfMeasure": (UNITS, api.get_units_of_measure),
    "commodityAttributes": (ATTRIBUTES, api.get_commodity_attributes),
}
NO_LIVE_LIST: dict[str, str] = {}  # every packaged list is compared

WHEAT, CORN = "0410000", "0440000"
VINTAGE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


async def test_get_data_live() -> None:
    result = await tasks.get_data_async(WHEAT, 2023, country_code="US")
    assert result.data
    assert {r.country_code for r in result.data} == {"US"}
    assert any(r.attribute_id == AttributeId.PRODUCTION for r in result.data)
    assert result.meta.vintage is not None
    assert VINTAGE.match(result.meta.vintage)
    assert result.meta.published_at is None
    snapshot = Gateway.policy.snapshot()
    assert snapshot is not None
    assert snapshot.limit == 1000


async def test_get_data_of_a_market_year_without_data_live() -> None:
    """Market year 1900, which PSD answers with its empty 404: the empty list with the note that
    names that answer."""
    result = await tasks.get_data_async(WHEAT, 1900, country_code="US")
    assert result.data == []
    (note,) = result.meta.notes
    assert note.startswith("PSD answered GET "), note
    assert f"/commodity/{WHEAT}/country/US/year/1900 with HTTP 404 and an empty body" in note, note
    assert result.meta.vintage is None


async def test_get_data_of_valid_codes_without_data_live() -> None:
    """Bermuda (``BD``; PSD's ``BM`` is Burma) in 2023, valid codes without data, which PSD
    answers with ``[]``: the empty list without a note."""
    result = await tasks.get_data_async(WHEAT, 2023, country_code="BD")
    assert result.data == []
    assert result.meta.notes == []
    assert result.meta.vintage is None


async def test_get_data_of_every_country_live() -> None:
    """Every country at once, the largest answer: rows of more than one country, with the
    newest release of its records as its vintage."""
    result = await tasks.get_data_async(WHEAT, 2023)
    assert len({r.country_code for r in result.data}) > 1
    assert result.meta.vintage is not None
    assert VINTAGE.match(result.meta.vintage)


async def test_get_world_data_live() -> None:
    result = await tasks.get_world_data_async(WHEAT, 2023)
    assert {r.country_code for r in result.data} == {"00"}
    assert result.meta.vintage is not None
    assert VINTAGE.match(result.meta.vintage)


async def test_get_release_dates_live() -> None:
    result = await tasks.get_release_dates_async(WHEAT, market_year=2023, country_code="US")
    assert len(result.data) == 1
    assert result.data[0].release_month in range(1, 13)
    assert result.meta.published_at is None


async def test_get_data_of_a_market_year_not_released_live(
    record_property: Callable[[str, object], None],
) -> None:
    """The market year after the newest that wheat's release list names, the list that core's
    cache answers where the test above read it within its lifetime: PSD has not released it and
    answers ``[]``, as the note "A market year not released answers the empty list" of
    ``docs/upstream/OBSERVED.md`` records for 2027, so the empty list without a note."""
    listed = await tasks.get_release_dates_async(WHEAT)
    market_year = max(r.market_year for r in listed.data) + 1
    record_property("market_year", market_year)
    result = await tasks.get_data_async(WHEAT, market_year, country_code="US")
    assert result.data == []
    assert result.meta.notes == []
    assert result.meta.vintage is None


async def test_get_time_series_live(record_property: Callable[[str, object], None]) -> None:
    result = await tasks.get_time_series_async(
        CORN, "US", start_year=2021, end_year=2023, attribute_id=AttributeId.PRODUCTION
    )
    assert [r.market_year for r in result.data] == [2021, 2022, 2023]
    assert {(r.country_code, r.attribute_id) for r in result.data} == {("US", 28)}
    assert result.meta.vintage is not None
    assert VINTAGE.match(result.meta.vintage)
    (note,) = result.meta.notes
    assert note.startswith("Market years in the order of the rows: 2021 with 1 row"), note
    record_property("series", [(r.market_year, str(r.value), r.unit_id) for r in result.data])
    record_property("vintage", result.meta.vintage)


async def test_get_time_series_of_several_attributes_live() -> None:
    """``attribute_id`` as a list, one market year, which core's cache answers where the series
    above read it within its lifetime."""
    ids = [AttributeId.PRODUCTION, AttributeId.EXPORTS]
    result = await tasks.get_time_series_async(
        CORN, "US", start_year=2023, end_year=2023, attribute_id=ids
    )
    assert {(r.country_code, r.market_year) for r in result.data} == {("US", 2023)}
    assert {r.attribute_id for r in result.data} == {28, 88}
    assert result.meta.request["attribute_id"] == [28, 88]
    assert result.meta.vintage is not None
    assert VINTAGE.match(result.meta.vintage)


async def test_get_release_dates_since_live() -> None:
    """``since``: the whole wheat list filtered after it, which core's cache answers where the
    test above read it within its lifetime."""
    result = await tasks.get_release_dates_async(WHEAT, since="2020-01")
    assert result.data
    assert all((r.release_year, r.release_month) > (2020, 1) for r in result.data)
    assert result.meta.request == {"commodity_code": WHEAT, "since": "2020-01"}
