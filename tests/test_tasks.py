"""Replay tests on recorded fixtures, at least one per task (conventions §10).

``/add-endpoint`` and ``/record-fixture`` add them.
"""

import inspect
import re
from collections.abc import Callable
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
import respx
from xippios.core import InvalidRequestError, NotFoundError, ResultCap, UnknownCode
from xippios.core.mcp import ToolSet
from xippios.core.testing import fixture_path, load_fixture, mcp_call
from xippios.usda.fas import NoDataForYear

from xippios.usda.psd import __version__, tasks
from xippios.usda.psd import mcp as psd_mcp
from xippios.usda.psd._client import BASE_URL
from xippios.usda.psd.enums import AttributeId, UnitId
from xippios.usda.psd.mcp import server

WHEAT, CORN, SOYBEANS = "0410000", "0440000", "2222000"
DATA = "get_country_commodity_data_by_year"
ALL = "get_commodity_data_by_year"
WORLD = "get_world_commodity_data_by_year"
RELEASES = "get_data_release_info"
ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
WORLD_HINT = "use get_world_data (over MCP, the tool usda_psd_get_world_data) for world data"
"""How a refusal names the task to call instead and its tool (conventions §8)."""


def no_data(path: str) -> str:
    """The note of the empty answer for PSD's empty 404 at ``path``, which names the task it
    points to and its tool, since an agent over MCP calls the tool (conventions §8)."""
    return (
        f"PSD answered GET {path} with HTTP 404 and an empty body, its answer for a market year "
        "it holds no data for; get_release_dates (over MCP, the tool usda_psd_get_release_dates) "
        "names the market years that hold data."
    )


def test_get_data_for_one_country(replay_fixture: Callable[[str, str], respx.Route]) -> None:
    data = replay_fixture(DATA, "wheat_us_2023")
    result = tasks.get_data(WHEAT, 2023, country_code="US")
    assert data.call_count == 1, "one call: vintage comes from the records"
    assert len(result.data) == 15
    production = next(r for r in result.data if r.attribute_id == AttributeId.PRODUCTION)
    assert production.value == Decimal("49095.0")
    assert production.unit_id == UnitId._1000_MT
    assert result.meta.source == "usda-psd"
    assert result.meta.endpoint == "PSDData_GetCountryCommodityDataByYear"
    assert result.meta.request == {
        "commodity_code": WHEAT,
        "market_year": 2023,
        "country_code": "US",
    }
    assert result.meta.vintage == "2026-07"
    assert result.meta.published_at is None
    assert data.calls.last.request.headers["Accept"] == "application/json"
    names = result.meta.names
    assert set(names) == {"commodity_code", "country_code", "attribute_id", "unit_id"}
    assert (names["commodity_code"], names["country_code"]) == (
        {WHEAT: "Wheat"},
        {"US": "United States"},
    )
    assert names["attribute_id"]["28"] == "Production"
    assert len(names["attribute_id"]) == 15, "every attribute of the rows"
    assert names["unit_id"]["8"] == "(1000 MT)", "upstream's padding collapsed"
    assert result.meta.notes == [], "every code of the rows is in its packaged list"


def test_get_data_for_every_country(replay_fixture: Callable[[str, str], respx.Route]) -> None:
    """``country/all``: records carry different releases; ``vintage`` is the latest. The
    fixture is cut (sdk-core ADR-0040, decision 5), so the shape is checked, not the count."""
    route = replay_fixture(ALL, "wheat_all_2023")
    result = tasks.get_data(WHEAT, 2023)
    assert route.call_count == 1
    assert result.meta.endpoint == "PSDData_GetCommodityDataByYear"
    assert result.meta.request == {"commodity_code": WHEAT, "market_year": 2023}
    assert {r.market_year for r in result.data} == {2023}
    assert len({r.country_code for r in result.data}) > 1
    assert len({(r.calendar_year, r.month) for r in result.data}) > 1
    assert result.meta.vintage == "2026-11"
    assert result.meta.published_at is None
    assert set(result.meta.names["country_code"]) == {r.country_code for r in result.data}
    assert result.meta.names["country_code"]["AR"] == "Argentina"


def test_get_data_since_keeps_the_records_of_later_releases(
    replay_fixture: Callable[[str, str], respx.Route],
) -> None:
    """``since`` keeps the records whose ``calendar_year`` and ``month`` name a release
    strictly later than it, after the one request, and ``meta.vintage`` stays the newest
    release of the whole answer, so an answer that keeps no record still carries the marker
    of the next call (conventions §4; sdk-core ADR-0052, ADR-0061, decision 4;
    https://github.com/xippios/sdk-usda-psd/issues/39). The cut answer for every country
    holds 11 countries last revised in 2026-09, two in 2026-10 and two in 2026-11."""
    route = replay_fixture(ALL, "wheat_all_2023")
    every = tasks.get_data(WHEAT, 2023).data
    later = tasks.get_data(WHEAT, 2023, since="2026-08")
    assert later.data == [r for r in every if (r.calendar_year, r.month) > (2026, 8)]
    assert {(r.calendar_year, r.month) for r in later.data} == {(2026, 9), (2026, 10), (2026, 11)}
    assert {r.country_code for r in later.data} == {
        *("AR", "BR", "CA", "CF", "CI", "E4", "GU", "GY", "KE", "LY", "MU"),
        *("DR", "HA"),
        *("CO", "PA"),
    }
    assert later.meta.vintage == "2026-11"
    assert later.meta.request == {"commodity_code": WHEAT, "market_year": 2023, "since": "2026-08"}
    assert set(later.meta.names["country_code"]) == {r.country_code for r in later.data}
    none = tasks.get_data(WHEAT, 2023, since="2026-11")
    assert none.data == [], "the release since names is not kept"
    assert none.meta.vintage == "2026-11", "nothing newer, and the marker to store again"
    assert none.meta.notes == []
    assert route.call_count == 1, "core's cache answers the calls after the first"


def test_get_data_refuses_a_since_it_cannot_read_before_any_request(
    respx_mock: respx.MockRouter,
) -> None:
    """``since`` is read by ``params.validate_since``, the reader that core's ``newer_than`` is
    handed, before the request, so a month without its zero is refused with nothing sent
    (conventions §4 and §5); respx has no route mounted."""
    for since in ("2026-8", "2026-13", "2026-09-15"):
        with pytest.raises(
            InvalidRequestError, match="since must be a PSD release month"
        ) as refused:
            tasks.get_data(WHEAT, 2023, since=since)
        assert "Nothing was sent." in str(refused.value)
    with pytest.raises(InvalidRequestError, match="got '2026-8'"):
        tasks.get_data(WHEAT, 2023, country_code="US", since="2026-8")
    assert not respx_mock.calls


@pytest.mark.anyio
async def test_get_data_since_through_the_tool(
    replay_fixture: Callable[[str, str], respx.Route],
) -> None:
    replay_fixture(ALL, "wheat_all_2023")
    arguments = {"commodity_code": WHEAT, "market_year": 2023, "since": "2026-09"}
    payload = await mcp_call(server, "usda_psd_get_data", arguments)
    assert {row["country_code"] for row in payload["data"]} == {"CO", "DR", "HA", "PA"}
    assert len(payload["data"]) == 60
    assert "note" not in payload
    assert payload["meta"]["vintage"] == "2026-11"
    assert payload["meta"]["request"] == arguments
    with pytest.raises(AssertionError, match="InvalidRequestError: since must be a PSD release"):
        await mcp_call(server, "usda_psd_get_data", {**arguments, "since": "2026-8"})


@pytest.mark.anyio
async def test_since_says_that_the_package_filters_after_the_one_request() -> None:
    """Conventions §2 (sdk-core ADR-0061, decision 2): a filter of the package's own says in
    its task's docstring that the package filters after the fetch. It stands under ``Args:``,
    so the tool's input schema carries it and the description before it keeps its bound."""
    tools = {tool.name: tool for tool in await server.list_tools()}
    since = tools["usda_psd_get_data"].input_schema["properties"]["since"]["description"]
    assert (
        "PSD's data operations take no release, so the package keeps the records of later "
        "releases after the one request, which fetches the whole answer."
    ) in " ".join(since.split())


def test_get_world_data(replay_fixture: Callable[[str, str], respx.Route]) -> None:
    world = replay_fixture(WORLD, "wheat_world_2023")
    result = tasks.get_world_data(WHEAT, 2023)
    assert world.call_count == 1
    assert result.meta.endpoint == "PSDData_GetWorldCommodityDataByYear"
    assert result.meta.request == {"commodity_code": WHEAT, "market_year": 2023}
    assert len(result.data) == 15
    assert {r.country_code for r in result.data} == {"00"}
    assert {(r.calendar_year, r.month) for r in result.data} == {(2026, 11)}
    assert result.meta.vintage == "2026-11"
    assert result.meta.published_at is None
    assert "country_code" not in result.meta.names, "the world's 00 is no packaged country"
    assert result.meta.names["commodity_code"] == {WHEAT: "Wheat"}
    assert result.meta.notes == [
        "The packaged countries list (fetched 2026-10-28) holds no name for country_code 00 "
        "of this answer, so meta.names leaves it out."
    ]


def test_vintage_is_none_for_an_empty_answer() -> None:
    assert tasks._vintage([]) is None


def test_get_release_dates(replay_fixture: Callable[[str, str], respx.Route]) -> None:
    route = replay_fixture(RELEASES, "wheat")
    result = tasks.get_release_dates(WHEAT)
    assert result.data
    assert {r.commodity_code for r in result.data} == {WHEAT}
    assert result.meta.endpoint == "PSDData_GetDataReleaseInfo"
    assert result.meta.request == {"commodity_code": WHEAT}, "filters left None are left out"
    assert result.meta.published_at is None
    assert result.meta.vintage == "2026-11", "the newest release of the cut list"
    assert route.call_count == 1
    assert result.meta.names["commodity_code"] == {WHEAT: "Wheat"}
    assert set(result.meta.names["country_code"]) == {r.country_code for r in result.data}


def test_release_dates_vintage_is_the_newest_release_of_the_whole_list(
    replay_fixture: Callable[[str, str], respx.Route],
) -> None:
    """``meta.vintage`` of ``get_release_dates`` is the newest release of upstream's whole
    list, ``"YYYY-MM"`` as the data tasks write it, also where the filters or ``since`` keep
    none of it, so a stored vintage polls for a newer release with one request (conventions
    §4: the newest where an answer holds several, that of the whole upstream answer)."""
    route = replay_fixture(RELEASES, "wheat")
    every = tasks.get_release_dates(WHEAT)
    newest = max((r.release_year, r.release_month) for r in every.data)
    assert every.meta.vintage == f"{newest[0]:04d}-{newest[1]:02d}" == "2026-11"
    one = tasks.get_release_dates(WHEAT, market_year=2023, country_code="US")
    assert [(r.release_year, r.release_month) for r in one.data] == [(2026, 7)]
    assert one.meta.vintage == "2026-11", "the whole list's, not the record's"
    polled = tasks.get_release_dates(WHEAT, since=every.meta.vintage)
    assert polled.data == []
    assert polled.meta.vintage == "2026-11", "nothing newer, and the marker to store again"
    assert route.call_count == 1


def recorded_together(wrapper: str, case: str) -> bool:
    """Whether the answer ``case`` and the release list were recorded within the same hour."""
    answer = load_fixture(fixture_path(FIXTURES, wrapper, case)).recorded_at
    listed = load_fixture(fixture_path(FIXTURES, RELEASES, "wheat")).recorded_at
    return abs(answer - listed) < timedelta(hours=1)


def month(release: tuple[int, int]) -> str:
    """A release as ``meta.vintage`` writes it, ``"YYYY-MM"``."""
    return f"{release[0]:04d}-{release[1]:02d}"


def test_one_countrys_vintage_is_its_record_in_the_release_list(
    replay_fixture: Callable[[str, str], respx.Route],
) -> None:
    """``meta.vintage`` of one country's answer equals the release list's record of the same
    commodity, market year and country, both recorded in one turn, so the data tasks take the
    vintage from the records and send no second request
    (https://github.com/xippios/sdk-usda-psd/issues/24)."""
    data = replay_fixture(DATA, "wheat_us_2023")
    replay_fixture(RELEASES, "wheat")
    answer = tasks.get_data(WHEAT, 2023, country_code="US")
    (record,) = tasks.get_release_dates(WHEAT, market_year=2023, country_code="US").data
    assert answer.meta.vintage == month((record.release_year, record.release_month))
    assert data.call_count == 1
    assert recorded_together(DATA, "wheat_us_2023")


def test_every_countrys_vintage_is_its_record_in_the_release_list(
    replay_fixture: Callable[[str, str], respx.Route],
) -> None:
    """Each country of the answer for every country was last revised by the release the list
    names for it in market year 2023, and ``meta.vintage`` is the newest of those of the
    countries the cut answer holds (https://github.com/xippios/sdk-usda-psd/issues/24)."""
    replay_fixture(ALL, "wheat_all_2023")
    replay_fixture(RELEASES, "wheat")
    answer = tasks.get_data(WHEAT, 2023)
    listed = {
        r.country_code: (r.release_year, r.release_month)
        for r in tasks.get_release_dates(WHEAT, market_year=2023).data
    }
    revised: dict[str, tuple[int, int]] = {}
    for r in answer.data:
        revised[r.country_code] = max(
            revised.get(r.country_code, (0, 0)), (r.calendar_year, r.month)
        )
    assert len(revised) > 1
    assert revised == {country: listed.get(country) for country in revised}
    assert answer.meta.vintage == month(max(revised.values()))
    assert recorded_together(ALL, "wheat_all_2023")


def test_the_worlds_vintage_is_the_newest_record_of_its_market_year(
    replay_fixture: Callable[[str, str], respx.Route],
) -> None:
    """The world's answer carries the newest release the list names for any country in market
    year 2023 (https://github.com/xippios/sdk-usda-psd/issues/24)."""
    replay_fixture(WORLD, "wheat_world_2023")
    replay_fixture(RELEASES, "wheat")
    answer = tasks.get_world_data(WHEAT, 2023)
    listed = tasks.get_release_dates(WHEAT, market_year=2023).data
    assert listed, "the cut list holds market year 2023"
    assert answer.meta.vintage == month(max((r.release_year, r.release_month) for r in listed))
    assert recorded_together(WORLD, "wheat_world_2023")


def test_no_text_expects_what_a_market_year_not_released_answers() -> None:
    """The note of an empty answer, the docstrings of ``tasks.py``, ``OBSERVED.md`` and the
    agent file ``CLAUDE.md`` state what PSD was recorded answering for the market year after the
    newest of its release list, and none says what it is expected to answer
    (https://github.com/xippios/sdk-usda-psd/issues/25)."""
    texts = {
        "tasks.py": Path(tasks.__file__).read_text(encoding="utf-8"),
        "OBSERVED.md": (ROOT / "docs" / "upstream" / "OBSERVED.md").read_text(encoding="utf-8"),
        "CLAUDE.md": (ROOT / "CLAUDE.md").read_text(encoding="utf-8"),
    }
    expecting = re.compile(r"expected\s+to\s+answer")
    assert {name for name, text in texts.items() if expecting.search(text)} == set()


def test_a_dated_note_of_what_psd_answered_stands_in_observed_alone() -> None:
    """Every module under ``src/xippios/usda/psd/``, ``CLAUDE.md`` and the live tests, which
    mount no recording, say what PSD answered without the probe's date and cite its note by the
    path of ``docs/upstream/OBSERVED.md`` and the note's heading, which stands there, so a later
    probe dates the note again in one place (conventions §3; sdk-core ADR-0044, decision 3;
    https://github.com/xippios/sdk-usda-psd/issues/80,
    https://github.com/xippios/sdk-usda-psd/issues/88). A clause that names a date beside what
    PSD answered, what was recorded or what a page read stated, a sentence's first word among
    them, is such a date; the date of a decision or of a script's run is no answer of PSD and
    stays. A docstring's quotes end a clause too, so that no clause runs on through the code
    into the next docstring. The models name their fixtures, whose ``recorded_at`` dates each
    recording (https://github.com/xippios/sdk-usda-psd/issues/85), the client the note on the
    gateway's quota, which quotes api.data.gov's developer manual
    (https://github.com/xippios/sdk-usda-psd/pull/87#pullrequestreview-6201017587), and the
    wrapper of ``country/all`` the note on its size. A clause that the pattern meets for a
    date of no answer of PSD is named in ``not_answers`` with its reason. A key of either map
    that names no file the test reads fails it, and so does an entry of ``not_answers`` that
    meets no clause. Every failing clause and citation is listed at once."""
    observed = (ROOT / "docs" / "upstream" / "OBSERVED.md").read_text(encoding="utf-8")
    headings = set(re.findall(r"^#+ (.+)$", observed, re.MULTILINE))
    released = "A market year not released answers the empty list"
    package = Path(tasks.__file__).parent
    texts = {path.relative_to(package).as_posix(): path for path in sorted(package.rglob("*.py"))}
    texts |= {"test_live.py": ROOT / "tests" / "test_live.py", "CLAUDE.md": ROOT / "CLAUDE.md"}
    notes_cited = {
        "tasks.py": {released},
        "models.py": {"A data record names the release that last revised it"},
        "_client.py": {"The gateway's hourly quota"},
        "api/get_commodity_data_by_year.py": {"Every country at once"},
        "test_live.py": {released},
        "CLAUDE.md": {
            "The backend document's host refuses a request without a key",
            released,
            "No page read states PSD's release day or time",
        },
    }
    not_answers = {
        ("params.py", "amended 2026-11-22"): (
            "the date of a decision, sdk-core's amendment of ADR-0045; its read is the function's"
        ),
    }
    date = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
    answered = re.compile(r"\b(?:answered|recorded|read)\b", re.IGNORECASE)
    citation = re.compile(r'the note "([^"]+)" of `+docs/upstream/OBSERVED\.md`+')
    keys = notes_cited.keys() | {file for file, _ in not_answers}
    found = [f"{key} names no file the test reads" for key in sorted(keys - texts.keys())]
    for name, path in texts.items():
        text = " ".join(path.read_text(encoding="utf-8").split())
        clauses = re.split(r'(?<=[.;|])\s|"""', text)
        dated = [c for c in clauses if date.search(c) and answered.search(c)]
        named = [words for file, words in not_answers if file == name]
        found += [f"{name}: {c}" for c in dated if not any(w in c for w in named)]
        found += [f"{name}: {w!r} meets no clause" for w in named if not any(w in c for c in dated)]
        cited = set(citation.findall(text))
        notes = notes_cited.get(name, set())
        found += [f"{name} cites no note {n!r}" for n in sorted(notes - cited)]
        found += [f"{name} cites {n!r}, not a heading of OBSERVED.md" for n in cited - headings]
    assert found == []


@pytest.mark.anyio
async def test_the_release_list_tool_carries_its_vintage(
    replay_fixture: Callable[[str, str], respx.Route],
) -> None:
    replay_fixture(RELEASES, "wheat")
    payload = await mcp_call(
        server, "usda_psd_get_release_dates", {"commodity_code": WHEAT, "since": "2026-11"}
    )
    assert payload["data"] == []
    assert payload["meta"]["vintage"] == "2026-11"


def test_get_release_dates_filters_after_the_one_call(
    replay_fixture: Callable[[str, str], respx.Route],
) -> None:
    """The cut list holds the newest market years, part of 2012 to 2026 (upstream orders it by
    market year), so the filters are checked on 2023 and against the unfiltered answer."""
    route = replay_fixture(RELEASES, "wheat")
    every = tasks.get_release_dates(WHEAT).data
    one = tasks.get_release_dates(WHEAT, market_year=2023, country_code="US")
    assert [(r.country_code, r.market_year, r.release_year, r.release_month) for r in one.data] == [
        ("US", 2023, 2026, 7)
    ]
    assert one.meta.request == {"commodity_code": WHEAT, "market_year": 2023, "country_code": "US"}
    year = tasks.get_release_dates(WHEAT, market_year=2023)
    assert year.data == [r for r in every if r.market_year == 2023]
    assert len({r.country_code for r in year.data}) == len(year.data), "one per country"
    country = tasks.get_release_dates(WHEAT, country_code="US")
    assert country.data == [r for r in every if r.country_code == "US"]
    assert len({r.market_year for r in country.data}) == len(country.data), "one per market year"
    assert route.call_count == 1, "core's cache answers the three calls after the first"


def test_get_release_dates_since_keeps_later_releases_only(
    replay_fixture: Callable[[str, str], respx.Route],
) -> None:
    """Strictly after ``since``: the cut list's two newest releases are 2026-10, 21 records,
    and 2026-11, 162."""
    route = replay_fixture(RELEASES, "wheat")
    every = tasks.get_release_dates(WHEAT).data
    later = tasks.get_release_dates(WHEAT, since="2026-09")
    assert later.data == [r for r in every if (r.release_year, r.release_month) > (2026, 9)]
    assert {(r.release_year, r.release_month) for r in later.data} == {(2026, 10), (2026, 11)}
    assert len(later.data) == 183
    strictly = tasks.get_release_dates(WHEAT, since="2026-10")
    assert {(r.release_year, r.release_month) for r in strictly.data} == {(2026, 11)}, (
        "the release since names is not kept"
    )
    assert len(strictly.data) == 162
    assert strictly.meta.request == {"commodity_code": WHEAT, "since": "2026-10"}
    one_year = tasks.get_release_dates(WHEAT, market_year=2023, since="2026-09")
    assert [(r.country_code, r.market_year) for r in one_year.data] == [
        ("CO", 2023),
        ("DR", 2023),
        ("HA", 2023),
        ("PA", 2023),
        ("UZ", 2023),
    ]
    assert one_year.meta.request == {
        "commodity_code": WHEAT,
        "market_year": 2023,
        "since": "2026-09",
    }
    assert tasks.get_release_dates(WHEAT, since="2026-11").data == []
    assert route.call_count == 1, "core's cache answers the four calls after the first"


@pytest.mark.anyio
async def test_release_dates_since_through_the_tool(
    replay_fixture: Callable[[str, str], respx.Route],
) -> None:
    replay_fixture(RELEASES, "wheat")
    payload = await mcp_call(
        server,
        "usda_psd_get_release_dates",
        {"commodity_code": WHEAT, "country_code": "PK", "since": "2026-07"},
    )
    assert [
        (row["market_year"], row["release_year"], row["release_month"]) for row in payload["data"]
    ] == [(2026, 2026, 11)]
    assert "note" not in payload
    assert payload["meta"]["request"] == {
        "commodity_code": WHEAT,
        "country_code": "PK",
        "since": "2026-07",
    }
    with pytest.raises(AssertionError, match="InvalidRequestError: since must be a PSD release"):
        await mcp_call(
            server, "usda_psd_get_release_dates", {"commodity_code": WHEAT, "since": "2026-13"}
        )


def test_the_cut_tools_keep_the_familys_limits_with_a_note_of_their_own() -> None:
    """``get_data``, ``get_release_dates`` and ``get_time_series`` keep 200 rows or 64 KB,
    ``ResultCap``'s defaults, and name their filters; ``list_countries`` has 300 rows;
    every other tool has no entry, so core's default cap and note apply to it (conventions
    §8, sdk-core ADR-0038). The two tools of one request each are paged, since core's cache
    answers a continuation (sdk-core ADR-0061, decision 9), and the series keeps its newest
    market years and states the most that one call sends on the MCP server."""
    default = ResultCap()
    assert (default.max_rows, default.max_bytes, default.note) == (200, 65536, None)
    noted = ("get_data", "get_release_dates", "get_time_series")
    for name in noted:
        cap = tasks.MCP_CAPS[name]
        assert (cap.max_rows, cap.max_bytes) == (default.max_rows, default.max_bytes), name
        assert cap.note is not None, name
    assert tasks.MCP_CAPS["get_data"].paged
    assert tasks.MCP_CAPS["get_release_dates"].paged
    series = tasks.MCP_CAPS["get_time_series"]
    assert (series.paged, series.keep) == (False, "last")
    assert series.note is not None
    assert "at most 25 requests and 100 attempts with retries" in series.note
    assert tasks.MCP_CAPS["list_countries"].max_rows == 300
    assert set(tasks.MCP_CAPS) == {"list_countries", *noted}
    assert set(tasks.MCP_CAPS) < set(tasks.__all__)


@pytest.mark.anyio
async def test_a_cut_release_list_continues_from_the_cache(
    replay_fixture: Callable[[str, str], respx.Route],
) -> None:
    """Wheat's release list over MCP, every country and market year: cut at 200 rows with a
    note naming the tool's own filters and the ``offset`` to continue with, and the second
    page is the cache's, so the list is sent once (sdk-core ADR-0038, ADR-0061, decision 9;
    https://github.com/xippios/sdk-usda-psd/issues/31)."""
    route = replay_fixture(RELEASES, "wheat")
    every = tasks.get_release_dates(WHEAT).data
    payload = await mcp_call(server, "usda_psd_get_release_dates", {"commodity_code": WHEAT})
    assert len(payload["data"]) == 200
    assert payload["note"] == (
        f"showing 200 of {len(every)} rows (cap: 200 rows or 65536 bytes); pass market_year, "
        "country_code or since to narrow the list; continue with offset=200"
    )
    second = await mcp_call(
        server, "usda_psd_get_release_dates", {"commodity_code": WHEAT, "offset": 200}
    )
    assert second["data"] == [row.model_dump(mode="json") for row in every[200:400]]
    assert route.call_count == 1, "the first call's answer, kept in core's cache"


@pytest.mark.anyio
async def test_a_cut_answer_for_every_country_names_country_code_and_continues(
    replay_fixture: Callable[[str, str], respx.Route],
) -> None:
    route = replay_fixture(ALL, "wheat_all_2023")
    every = tasks.get_data(WHEAT, 2023).data
    arguments = {"commodity_code": WHEAT, "market_year": 2023}
    payload = await mcp_call(server, "usda_psd_get_data", arguments)
    assert len(payload["data"]) == 200
    assert payload["note"] == (
        f"showing 200 of {len(every)} rows (cap: 200 rows or 65536 bytes); pass country_code, "
        "e.g. US, for one country's rows, or since, e.g. \"2026-09\" (an earlier call's "
        "meta.vintage), for the records of later releases; continue with offset=200"
    )
    second = await mcp_call(server, "usda_psd_get_data", {**arguments, "offset": 200})
    assert second["data"] == [row.model_dump(mode="json") for row in every[200:400]]
    assert route.call_count == 1, "the first call's answer, kept in core's cache"


def test_get_release_dates_validates_its_filters(respx_mock: respx.MockRouter) -> None:
    with pytest.raises(UnknownCode, match="Omit country_code"):
        tasks.get_release_dates(WHEAT, country_code="all")
    with pytest.raises(UnknownCode, match="the release list has no world record"):
        tasks.get_release_dates(WHEAT, country_code="00")
    with pytest.raises(InvalidRequestError, match="four-digit year"):
        tasks.get_release_dates(WHEAT, market_year=23)
    for since in ("2026-13", "2026-00", "2026-9", "2026/09", "26-09", "2026-09-15", "", " 2026-09"):
        with pytest.raises(InvalidRequestError, match="since must be a PSD release month"):
            tasks.get_release_dates(WHEAT, since=since)
    with pytest.raises(InvalidRequestError, match="got 202609"):
        tasks.get_release_dates(WHEAT, since=202609)  # type: ignore[arg-type]
    assert not respx_mock.calls


def test_a_market_year_without_data_answers_the_empty_list_with_a_note(
    replay_fixture: Callable[[str, str], respx.Route],
) -> None:
    """Recorded: PSD's empty 404 for market year 1900. The list task answers the empty list
    with a note that names PSD's answer and points to ``get_release_dates``, and sends no
    second request (https://github.com/xippios/sdk-usda-esr/issues/88, the maintainer's
    decision of 2026-11-26)."""
    route = replay_fixture(DATA, "unknown_year")
    result = tasks.get_data(WHEAT, 1900, country_code="US")
    assert result.data == []
    assert result.meta.notes == [no_data("/api/psd/commodity/0410000/country/US/year/1900")]
    assert result.meta.endpoint == "PSDData_GetCountryCommodityDataByYear"
    assert (result.meta.vintage, result.meta.published_at) == (None, None)
    assert result.meta.names == {
        "commodity_code": {WHEAT: "Wheat"},
        "country_code": {"US": "United States"},
    }, "the codes asked for"
    assert result.meta.request == {
        "commodity_code": WHEAT,
        "market_year": 1900,
        "country_code": "US",
    }
    assert route.call_count == 1, "no second request"


def test_unknown_codes_are_refused_before_any_request(respx_mock: respx.MockRouter) -> None:
    """respx is active with no routes mounted, so any upstream call would fail loudly."""
    with pytest.raises(UnknownCode, match="0410000 \\(Wheat\\)"):
        tasks.get_data("0410001", 2023, country_code="US")
    with pytest.raises(UnknownCode, match="'XX' is not a country_code"):
        tasks.get_data(WHEAT, 2023, country_code="XX")
    with pytest.raises(UnknownCode, match=re.escape(WORLD_HINT)) as world:
        tasks.get_data(WHEAT, 2023, country_code="00")
    assert world.value.closest == ()
    with pytest.raises(UnknownCode, match="Omit country_code for every country"):
        tasks.get_data(WHEAT, 2023, country_code="all")
    with pytest.raises(UnknownCode):
        tasks.get_world_data("9999999", 2023)
    with pytest.raises(UnknownCode):
        tasks.get_release_dates("wheat")
    with pytest.raises(InvalidRequestError, match="four-digit year"):
        tasks.get_data(WHEAT, 23, country_code="US")
    assert not respx_mock.calls


@pytest.mark.anyio
async def test_mcp_tool_call_end_to_end(replay_fixture: Callable[[str, str], respx.Route]) -> None:
    replay_fixture(DATA, "wheat_us_2023")
    payload = await mcp_call(
        server,
        "usda_psd_get_data",
        {"commodity_code": WHEAT, "market_year": 2023, "country_code": "US"},
    )
    assert len(payload["data"]) == 15
    production = next(row for row in payload["data"] if row["attribute_id"] == 28)
    assert production == {
        "commodity_code": "0410000",
        "country_code": "US",
        "market_year": 2023,
        "calendar_year": 2026,
        "month": 7,
        "attribute_id": 28,
        "unit_id": 8,
        "value": 49095.0,
    }
    assert payload["meta"]["endpoint"] == "PSDData_GetCountryCommodityDataByYear"
    assert payload["meta"]["published_at"] is None
    assert payload["meta"]["vintage"] == "2026-07"


@pytest.mark.anyio
async def test_value_is_a_json_number_through_both_adapters(
    replay_fixture: Callable[[str, str], respx.Route],
) -> None:
    """``Decimal`` in Python, a JSON number on the wire, never a string (sdk-core ADR-0031,
    decision 1): a JSON integer where upstream sends no fractional digit, else a JSON float,
    as core reads the decimal's exponent (sdk-core ADR-0067, decision 10). PSD's recorded
    answers carry four fractional digits, ``222218.0000``, so their values stay floats."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from xippios.usda.psd.http import router

    replay_fixture(WORLD, "wheat_world_2023")
    payload = await mcp_call(
        server, "usda_psd_get_world_data", {"commodity_code": WHEAT, "market_year": 2023}
    )
    values = [row["value"] for row in payload["data"]]
    assert values
    recorded = tasks.get_world_data(WHEAT, 2023).data
    exponents = [record.value.as_tuple().exponent for record in recorded]
    assert [type(value) for value in values] == [
        int if isinstance(exponent, int) and exponent >= 0 else float for exponent in exponents
    ]
    assert {type(value) for value in values} == {float}, "upstream sends fractional digits"
    app = FastAPI()
    app.include_router(router)
    http = TestClient(app)
    response = http.get(
        "/usda-psd/get_world_data", params={"commodity_code": WHEAT, "market_year": 2023}
    )
    assert response.status_code == 200, response.text
    assert [row["value"] for row in response.json()["data"]] == values
    yields = [row["value"] for row in response.json()["data"] if row["attribute_id"] == 184]
    assert yields == [3.5622]


SIGNATURES = {
    "get_data": (["commodity_code", "market_year"], ["country_code", "since"]),
    "get_world_data": (["commodity_code", "market_year"], []),
    "get_time_series": (
        ["commodity_code", "country_code"],
        ["start_year", "end_year", "attribute_id"],
    ),
    "get_release_dates": (["commodity_code"], ["market_year", "country_code", "since"]),
    "list_countries": ([], ["region_code", "search"]),
    "list_commodities": ([], ["search"]),
    "list_commodity_attributes": ([], ["search"]),
    "list_regions": ([], []),
    "list_units_of_measure": ([], []),
}
"""Each task's arguments that identify a record, positional in the order of upstream's path,
and its filters and arguments of the package's own, keyword-only
(https://github.com/xippios/sdk-usda-esr/issues/60, part 1)."""


@pytest.mark.parametrize("name", sorted(SIGNATURES))
def test_a_task_takes_what_identifies_a_record_by_position_and_the_rest_by_keyword(
    name: str,
) -> None:
    """The sync task and its async twin alike, so that one concept stands at one position in
    every task (sdk-core ADR-0061, decision 5)."""
    positional, keyword = SIGNATURES[name]
    for task in (getattr(tasks, name), getattr(tasks, f"{name}_async")):
        parameters = inspect.signature(task).parameters.values()
        assert [p.name for p in parameters if p.kind is p.POSITIONAL_OR_KEYWORD] == positional
        assert [p.name for p in parameters if p.kind is p.KEYWORD_ONLY] == keyword


def test_a_filter_by_position_is_refused_before_any_request(
    respx_mock: respx.MockRouter,
) -> None:
    """Python refuses a filter passed by position, as the tasks' signatures take them by
    keyword alone; respx has no route mounted, so nothing is sent."""
    calls: list[Callable[[], object]] = [
        lambda: tasks.get_data(WHEAT, 2023, "US"),  # type: ignore[call-arg]
        lambda: tasks.get_release_dates(WHEAT, 2023),  # type: ignore[call-arg]
        lambda: tasks.get_time_series(WHEAT, "US", 2021, 2023),  # type: ignore[call-arg]
        lambda: tasks.list_countries("R01"),  # type: ignore[call-arg]
        lambda: tasks.list_commodities("wheat"),  # type: ignore[call-arg]
        lambda: tasks.list_commodity_attributes("stocks"),  # type: ignore[call-arg]
    ]
    for call in calls:
        with pytest.raises(TypeError, match="positional argument"):
            call()
    assert not respx_mock.calls


@pytest.mark.anyio
async def test_the_adapters_take_the_arguments_by_name_as_before(
    replay_fixture: Callable[[str, str], respx.Route],
) -> None:
    """Over MCP every argument is named, so the order changes nothing there."""
    replay_fixture(DATA, "wheat_us_2023")
    payload = await mcp_call(
        server,
        "usda_psd_get_data",
        {"country_code": "US", "market_year": 2023, "commodity_code": WHEAT},
    )
    assert len(payload["data"]) == 15


@pytest.mark.parametrize("value", [2023.5, 2023.0, "2023"])
def test_a_market_year_that_is_no_whole_number_is_refused_before_any_request(
    respx_mock: respx.MockRouter, value: object
) -> None:
    """A float or a text is no market year, so every task refuses it before any request with
    ``InvalidRequestError`` that names the argument and the value, where ``2023.5`` passed the
    range check and reached the path as ``/year/2023.5``
    (https://github.com/xippios/sdk-usda-psd/issues/27)."""
    calls: list[tuple[str, Callable[[], object]]] = [
        ("market_year", lambda: tasks.get_data(WHEAT, value)),  # type: ignore[arg-type]
        ("market_year", lambda: tasks.get_world_data(WHEAT, value)),  # type: ignore[arg-type]
        ("market_year", lambda: tasks.get_release_dates(WHEAT, market_year=value)),  # type: ignore[arg-type]
        ("start_year", lambda: tasks.get_time_series(WHEAT, "US", start_year=value, end_year=2023)),  # type: ignore[arg-type]
        ("end_year", lambda: tasks.get_time_series(WHEAT, "US", start_year=2021, end_year=value)),  # type: ignore[arg-type]
    ]
    for param, call in calls:
        with pytest.raises(InvalidRequestError) as refused:
            call()
        assert str(refused.value).startswith(
            f"{param} must be a four-digit year such as 2023, got {value!r}. Nothing was sent."
        ), str(refused.value)
    assert not respx_mock.calls


def test_the_package_serves_the_nine_tasks_the_boundary_keeps() -> None:
    """The ranking, the pivot and the pick of the newest release leave by the boundary of a
    source package (sdk-core ADR-0060), with the models and the list of groupings of their
    own: a caller reads the same records from ``get_data`` and ``get_release_dates``."""
    from xippios.usda.psd import models

    assert sorted(tasks.__all__) == [
        "get_data",
        "get_release_dates",
        "get_time_series",
        "get_world_data",
        "list_commodities",
        "list_commodity_attributes",
        "list_countries",
        "list_regions",
        "list_units_of_measure",
    ]
    for name in ("get_balance_sheet", "get_top_countries", "get_latest_release", "GROUPINGS"):
        assert not hasattr(tasks, name), name
    for name in ("BalanceSheet", "BalanceSheetEntry"):
        assert not hasattr(models, name), name


def test_build_returns_the_tool_set_the_entry_point_serves() -> None:
    """``mcp.build()`` carries what ``tasks.py`` declares for the server, its caps and its
    instructions, with the package's version (conventions §8; sdk-core ADR-0063, decision 7);
    the rest of the package contract is the family check's."""
    tools = psd_mcp.build()
    assert isinstance(tools, ToolSet)
    assert dict(tools.caps or {}) == dict(tasks.MCP_CAPS)
    assert (tools.instructions, tools.version) == (tasks.MCP_INSTRUCTIONS, __version__)


def test_meta_retrieved_at_is_the_time_of_the_answer(
    replay_fixture: Callable[[str, str], respx.Route],
) -> None:
    """A task's ``meta.retrieved_at`` is the client's time of the answer it read (conventions
    §4): a second call within the cache's lifetime is answered by the cache and carries the
    time its entry was stored, the first call's."""
    route = replay_fixture(DATA, "wheat_us_2023")
    first = tasks.get_data(WHEAT, 2023, country_code="US")
    second = tasks.get_data(WHEAT, 2023, country_code="US")
    assert route.call_count == 1
    assert second.meta.retrieved_at == first.meta.retrieved_at
    assert second.data == first.data


def test_valid_codes_without_data_are_an_empty_result(
    replay_fixture: Callable[[str, str], respx.Route],
) -> None:
    """Recorded: wheat for Bermuda (BD; PSD's BM is Burma) in 2023 answers 200 with ``[]``.
    Empty means empty, not an error: no vintage, nothing else fetched."""
    route = replay_fixture(DATA, "no_data_valid_codes")
    result = tasks.get_data(WHEAT, 2023, country_code="BD")
    assert result.data == []
    assert (result.meta.vintage, result.meta.published_at) == (None, None)
    assert result.meta.request == {
        "commodity_code": WHEAT,
        "market_year": 2023,
        "country_code": "BD",
    }
    assert result.meta.names == {
        "commodity_code": {WHEAT: "Wheat"},
        "country_code": {"BD": "Bermuda"},
    }, "an answer without rows names what was asked for"
    assert route.call_count == 1


def test_a_market_year_without_data_answers_alike_for_every_country(
    replay_fixture: Callable[[str, str], respx.Route],
) -> None:
    """Recorded: ``country/all`` for 1900 answers 404 with an empty body, like one country."""
    route = replay_fixture(ALL, "year_1900")
    result = tasks.get_data(WHEAT, 1900)
    assert result.data == []
    assert result.meta.notes == [no_data("/api/psd/commodity/0410000/country/all/year/1900")]
    assert result.meta.endpoint == "PSDData_GetCommodityDataByYear"
    assert route.call_count == 1


def test_a_market_year_without_data_answers_alike_for_the_world(
    replay_fixture: Callable[[str, str], respx.Route],
) -> None:
    """Recorded: the world form for 1900 answers 404 with an empty body as well."""
    route = replay_fixture(WORLD, "year_1900")
    result = tasks.get_world_data(WHEAT, 1900)
    assert result.data == []
    assert result.meta.notes == [no_data("/api/psd/commodity/0410000/world/year/1900")]
    assert result.meta.endpoint == "PSDData_GetWorldCommodityDataByYear"
    assert result.meta.names == {"commodity_code": {WHEAT: "Wheat"}}
    assert route.call_count == 1


def test_a_market_year_not_released_answers_the_empty_list_without_a_note(
    replay_fixture: Callable[[str, str], respx.Route],
) -> None:
    """Recorded on 2026-12-04: market year 2027, the year after the newest of wheat's release
    list, answers HTTP 200 with ``[]`` for one country, so the list task answers the empty list
    with no vintage and no note, as valid codes without data do, and sends no second request
    (https://github.com/xippios/sdk-usda-psd/issues/25)."""
    route = replay_fixture(DATA, "wheat_us_2027")
    result = tasks.get_data(WHEAT, 2027, country_code="US")
    assert result.data == []
    assert result.meta.notes == []
    assert (result.meta.vintage, result.meta.published_at) == (None, None)
    assert result.meta.request == {
        "commodity_code": WHEAT,
        "market_year": 2027,
        "country_code": "US",
    }
    assert route.call_count == 1, "no second request"
    replay_fixture(RELEASES, "wheat")
    assert max(r.market_year for r in tasks.get_release_dates(WHEAT).data) == 2026
    assert recorded_together(DATA, "wheat_us_2027"), "the year after the list's newest"


def test_a_market_year_not_released_answers_alike_for_every_country(
    replay_fixture: Callable[[str, str], respx.Route],
) -> None:
    """Recorded on 2026-12-04: ``country/all`` for 2027 answers HTTP 200 with ``[]`` as well
    (https://github.com/xippios/sdk-usda-psd/issues/25)."""
    route = replay_fixture(ALL, "wheat_all_2027")
    result = tasks.get_data(WHEAT, 2027)
    assert result.data == []
    assert result.meta.notes == []
    assert result.meta.vintage is None
    assert result.meta.endpoint == "PSDData_GetCommodityDataByYear"
    assert route.call_count == 1
    assert recorded_together(ALL, "wheat_all_2027")


def test_a_market_year_not_released_answers_alike_for_the_world(
    replay_fixture: Callable[[str, str], respx.Route],
) -> None:
    """Recorded on 2026-12-04: the world form for 2027 answers HTTP 200 with ``[]`` as well
    (https://github.com/xippios/sdk-usda-psd/issues/25)."""
    route = replay_fixture(WORLD, "wheat_world_2027")
    result = tasks.get_world_data(WHEAT, 2027)
    assert result.data == []
    assert result.meta.notes == []
    assert result.meta.vintage is None
    assert result.meta.endpoint == "PSDData_GetWorldCommodityDataByYear"
    assert route.call_count == 1
    assert recorded_together(WORLD, "wheat_world_2027")


@pytest.mark.anyio
async def test_the_empty_answer_reaches_the_tool_with_its_note(
    replay_fixture: Callable[[str, str], respx.Route],
) -> None:
    replay_fixture(DATA, "unknown_year")
    payload = await mcp_call(
        server,
        "usda_psd_get_data",
        {"commodity_code": WHEAT, "market_year": 1900, "country_code": "US"},
    )
    assert payload["data"] == []
    assert payload["meta"]["notes"] == [no_data("/api/psd/commodity/0410000/country/US/year/1900")]


GATEWAY_NOT_FOUND = {
    "error": {
        "code": "NOT_FOUND",
        "message": "The requested URL was not found on this server.",
    }
}
"""NOT A RECORDING: api.data.gov's documented ``NOT_FOUND`` body, composed in the shape the
gateway documents and the shared package's tests hold (conventions §10, kind 2)."""


@pytest.mark.parametrize(
    ("path", "call"),
    [
        ("country/US/year/2023", lambda: tasks.get_data(WHEAT, 2023, country_code="US")),
        ("country/all/year/2023", lambda: tasks.get_data(WHEAT, 2023)),
        ("world/year/2023", lambda: tasks.get_world_data(WHEAT, 2023)),
    ],
    ids=["one_country", "every_country", "world"],
)
def test_the_gateways_not_found_propagates_unchanged(
    respx_mock: respx.MockRouter, path: str, call: Callable[[], object]
) -> None:
    """Only PSD's empty 404 means "no data for this market year"; the gateway's 404 says
    the route is wrong and reaches the caller as classify raised it. NOT RECORDED: the body is
    composed from api.data.gov's documented answer (conventions §10, kind 2)."""
    path = f"/api/psd/commodity/{WHEAT}/{path}"
    respx_mock.get(f"{BASE_URL}{path}").mock(
        return_value=httpx.Response(404, json=GATEWAY_NOT_FOUND)
    )
    with pytest.raises(NotFoundError) as info:
        call()
    assert not isinstance(info.value, NoDataForYear)
    assert str(info.value).startswith(f"api.data.gov has no route for GET {path}")
    assert "get_release_dates names" not in str(info.value)
