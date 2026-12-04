"""``scripts/record_releases.py`` offline: its limit, its run, what it writes and its stops.

The script records wheat's release list again, cut to its newest market years, the wheat
answers of 2023 on the three data forms, held against it, and the market year after the list's
newest on the same forms (https://github.com/xippios/sdk-usda-psd/issues/24,
https://github.com/xippios/sdk-usda-psd/issues/25). These tests send nothing upstream: the run
is answered from memory, and its fixtures are written under the test's own folder.
"""

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import httpx
import pytest
import respx
from xippios.core.testing import FixtureResponse, ReplayFixture, fixture_path, load_fixture

from xippios.usda.psd._client import BASE_URL
from xippios.usda.psd._version import __version__

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "record_releases.py"
FIXTURES = ROOT / "tests" / "fixtures"
PSD_CLIENT = f"xippios-usda-psd/{__version__} (+https://github.com/xippios)"
"""The User-Agent of this package's client, in core's one format (conventions §6)."""

DATA = "get_country_commodity_data_by_year"
ALL = "get_commodity_data_by_year"
WORLD = "get_world_commodity_data_by_year"
RELEASES = "get_data_release_info"
WHEAT = f"{BASE_URL}/api/psd/commodity/0410000"
LIST = f"{WHEAT}/dataReleaseDates"
US_2023, ALL_2023, WORLD_2023 = (
    f"{WHEAT}/country/US/year/2023",
    f"{WHEAT}/country/all/year/2023",
    f"{WHEAT}/world/year/2023",
)
US_2027, ALL_2027, WORLD_2027 = (
    f"{WHEAT}/country/US/year/2027",
    f"{WHEAT}/country/all/year/2027",
    f"{WHEAT}/world/year/2027",
)
SENT = [LIST, US_2023, ALL_2023, WORLD_2023, US_2027, ALL_2027, WORLD_2027]
"""The requests of a whole run, in order, the year after the list's newest 2027."""
WRITTEN = [
    (RELEASES, "wheat"),
    (DATA, "wheat_us_2023"),
    (ALL, "wheat_all_2023"),
    (WORLD, "wheat_world_2023"),
    (DATA, "wheat_us_2027"),
    (ALL, "wheat_all_2027"),
    (WORLD, "wheat_world_2027"),
]
"""The fixtures of a whole run, in order."""


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("record_releases", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["record_releases"] = module
    spec.loader.exec_module(module)
    return module


recorder = load_script()


def recorded(wrapper: str, case: str) -> FixtureResponse:
    return load_fixture(fixture_path(FIXTURES, wrapper, case)).response


def latest(wrapper: str, case: str) -> dict[str, tuple[int, int]]:
    """Each country's latest ``calendarYear``-``month`` in a recorded answer of 2023."""
    found: dict[str, tuple[int, int]] = {}
    for row in json.loads(recorded(wrapper, case).body):
        release = (int(row["calendarYear"]), int(row["month"]))
        found[row["countryCode"]] = max(found.get(row["countryCode"], release), release)
    return found


RELEASED = {**latest(ALL, "wheat_all_2023"), **latest(DATA, "wheat_us_2023")}
"""Each country's release of 2023 in the recorded answers: those of every country, cut at RS,
and the United States."""


def test_a_run_records_seven_exchanges_once_each() -> None:
    """The list, then three forms in two market years: 7 requests with the key, each sent once
    by core's ``record``, so 7 attempts."""
    assert recorder.LIMIT == 1 + 2 * len(recorder.FORMS) == 7
    assert [(form.wrapper, form.case) for form in recorder.FORMS] == [
        (DATA, "wheat_us"),
        (ALL, "wheat_all"),
        (WORLD, "wheat_world"),
    ]
    assert [form.cut for form in recorder.FORMS] == [None, 200_000, None]
    assert recorder.CUT == 200_000, "the cut of the recordings it redoes"
    assert recorder.YEAR == 2023
    assert recorder.FIXTURES == FIXTURES


# The run, answered from memory.


def listing(
    router: respx.MockRouter,
    releases: dict[str, tuple[int, int]],
    *,
    ordered: bool = True,
) -> respx.Route:
    """Mount the release list of ``releases`` in market year 2023 and one record of 2026.

    NOT RECORDED: the recorded release list of wheat changed in memory, its records'
    countries, market years and releases replaced by those of ``releases`` in market year 2023
    and one record of the United States in 2026, ordered by market year unless ``ordered`` is
    false, lists PSD was not recorded sending (conventions §10, kind 4).
    """
    answer = recorded(RELEASES, "wheat")
    shape = json.loads(answer.body)[0]
    rows = [
        {
            **shape,
            "countryCode": country,
            "marketYear": "2023",
            "releaseYear": str(year),
            "releaseMonth": f"{month:02d}",
        }
        for country, (year, month) in releases.items()
    ]
    rows.append(
        {
            **shape,
            "countryCode": "US",
            "marketYear": "2026",
            "releaseYear": "2026",
            "releaseMonth": "11",
        }
    )
    if not ordered:
        rows.reverse()
    content = json.dumps(rows).encode()
    return router.get(LIST).mock(
        return_value=httpx.Response(answer.status, headers=answer.headers, content=content)
    )


def dated(replay_fixture: ReplayFixture) -> None:
    """The recorded wheat answers of 2023, each at its own path."""
    replay_fixture(DATA, "wheat_us_2023")
    replay_fixture(ALL, "wheat_all_2023")
    replay_fixture(WORLD, "wheat_world_2023")


def empty_404s(replay_fixture: ReplayFixture) -> None:
    """Mount PSD's empty 404 at market year 2027 on the three forms.

    NOT RECORDED at 2027: PSD's recorded empty 404 of market year 1900 on each form, served at
    market year 2027, where the test asserts what the run writes for that answer, not that
    PSD sends it there (conventions §10, kind 3).
    """
    replay_fixture(DATA, "unknown_year", url=US_2027)
    replay_fixture(ALL, "year_1900", url=ALL_2027)
    replay_fixture(WORLD, "year_1900", url=WORLD_2027)


def run(tmp_path: Path) -> int:
    """One run, its fixtures and its manifest under ``tmp_path``."""
    keep, fixtures = tmp_path / "keep", tmp_path / "fixtures"
    return int(recorder.main(["--keep", str(keep), "--fixtures", str(fixtures)]))


def manifest(tmp_path: Path) -> list[list[str]]:
    text = (tmp_path / "keep" / "manifest.tsv").read_text(encoding="utf-8")
    return [line.split("\t") for line in text.splitlines()]


def written(tmp_path: Path) -> list[tuple[str, str]]:
    """The fixtures the run wrote, as ``(wrapper, case)``, sorted."""
    root = tmp_path / "fixtures"
    return sorted((path.parent.name, path.stem) for path in root.glob("*/*.json"))


def sent(router: respx.MockRouter) -> list[str]:
    return [str(call.request.url) for call in router.calls]


def test_a_run_records_the_list_then_2023_then_the_year_after(
    replay_fixture: ReplayFixture,
    respx_mock: respx.MockRouter,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Seven requests in order, each with the key and this package's User-Agent; each answer
    written where the plan has it, the answers of 2023 held against the list, and the empty
    404s of the year after stated as PSD's answer for a market year without data
    (conventions §10, kinds 3 and 4, as ``listing`` and ``empty_404s`` say)."""
    listing(respx_mock, RELEASED)
    dated(replay_fixture)
    empty_404s(replay_fixture)
    assert run(tmp_path) == 0
    assert sent(respx_mock) == SENT
    assert {call.request.headers["user-agent"] for call in respx_mock.calls} == {PSD_CLIENT}
    assert all("x-api-key" in call.request.headers for call in respx_mock.calls)
    assert written(tmp_path) == sorted(WRITTEN)
    statuses = [
        load_fixture(fixture_path(tmp_path / "fixtures", wrapper, case)).response.status
        for wrapper, case in WRITTEN
    ]
    assert statuses == [200, 200, 200, 200, 404, 404, 404]
    rows = manifest(tmp_path)
    assert [row[0] for row in rows] == [f"{wrapper}/{case}.json" for wrapper, case in WRITTEN]
    assert [row[5] for row in rows] == ["-", "2026-07", "2026-11", "2026-11", "-", "-", "-"]
    assert all(row[7].endswith("Z") for row in rows)
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == (
        "sending at most 7 requests with the key to https://api.fas.usda.gov through "
        "xippios-usda-psd's client, each once by core's record: 7 attempts at most"
    )
    assert lines[1] == (
        f"{RELEASES}/wheat: HTTP 200 with {len(RELEASED) + 1} records, {len(RELEASED)} "
        "countries in 2023, the newest market year 2026"
    )
    assert lines[2] == (
        f"{DATA}/wheat_us_2023: HTTP 200 with 15 records, vintage 2026-07, as the list's records "
        "of 2023"
    )
    assert lines[5] == (
        f"{DATA}/wheat_us_2027: HTTP 404 with an empty body, PSD's answer for a market year "
        "without data, as for 1900"
    )
    assert lines[-1] == "sent 7 requests"


def without_2023(router: respx.MockRouter) -> respx.Route:
    """Mount the recorded release list of wheat without its records of market year 2023.

    NOT RECORDED: the recorded release list of wheat changed in memory, its records of market
    year 2023 left out, a list PSD was not recorded sending (conventions §10, kind 4).
    """
    answer = recorded(RELEASES, "wheat")
    rows = [row for row in json.loads(answer.body) if row["marketYear"] != "2023"]
    content = json.dumps(rows).encode()
    return router.get(LIST).mock(
        return_value=httpx.Response(answer.status, headers=answer.headers, content=content)
    )


def test_a_list_without_2023_stops_the_run_after_its_one_request(
    respx_mock: respx.MockRouter, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The list without its records of 2023, written as it came; nothing more is sent, and the
    folder is refused to a second run (conventions §10, kind 4, as ``without_2023`` says)."""
    without_2023(respx_mock)
    assert run(tmp_path) == 1
    assert sent(respx_mock) == [LIST]
    assert written(tmp_path) == [(RELEASES, "wheat")]
    stop = "the recorded release list holds market years 2012 to 2026, no record of 2023"
    assert capsys.readouterr().out.splitlines()[-1] == f"stopped after 1 requests: {stop}"
    (row,) = manifest(tmp_path)
    assert row[:3] == [
        f"{RELEASES}/wheat.json",
        "/api/psd/commodity/0410000/dataReleaseDates",
        "200",
    ]
    assert row[6] == f"stopped: {stop}"
    with pytest.raises(SystemExit, match="holds a run already; nothing was sent"):
        run(tmp_path)
    assert sent(respx_mock) == [LIST], "a run that stopped is not sent again"


def test_a_list_out_of_market_year_order_stops_the_run(
    respx_mock: respx.MockRouter, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Its cut need not hold the newest market years (conventions §10, kind 4, as ``listing``
    says)."""
    listing(respx_mock, RELEASED, ordered=False)
    assert run(tmp_path) == 1
    assert sent(respx_mock) == [LIST]
    assert capsys.readouterr().out.splitlines()[-1] == (
        "stopped after 1 requests: the recorded release list is not ordered by market year, so "
        "its cut need not hold the newest market years"
    )


def test_a_vintage_that_differs_comes_back_and_the_run_goes_on(
    replay_fixture: ReplayFixture,
    respx_mock: respx.MockRouter,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """One country against its record, every country each against its own, and the world
    against the newest of the list; the fixtures are written all the same (conventions §10,
    kinds 3 and 4, as ``listing`` and ``empty_404s`` say)."""
    listing(respx_mock, {**RELEASED, "US": (2026, 6), "CO": (2026, 10), "PA": (2026, 10)})
    dated(replay_fixture)
    empty_404s(replay_fixture)
    assert run(tmp_path) == 2
    assert sent(respx_mock) == SENT
    assert written(tmp_path) == sorted(WRITTEN)
    lines = capsys.readouterr().out.splitlines()
    back = [line for line in lines if line.startswith("comes back to the maintainer: ")]
    assert back == [
        f"comes back to the maintainer: {DATA}/wheat_us_2023: the vintage differs from the "
        "list: US answers 2026-07, the list 2026-06",
        f"comes back to the maintainer: {ALL}/wheat_all_2023: the vintage differs from the "
        "list: CO answers 2026-11, the list 2026-10; PA answers 2026-11, the list 2026-10",
        f"comes back to the maintainer: {WORLD}/wheat_world_2023: the vintage differs from the "
        "list: the world answers 2026-11, the list's newest is 2026-10",
    ]
    assert lines[-4] == "sent 7 requests"


def test_the_year_after_is_recorded_as_it_came(
    replay_fixture: ReplayFixture,
    respx_mock: respx.MockRouter,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """HTTP 200 with ``[]`` is an empty answer, stated without a note; any other answer, a 503
    or records, is written as it came and comes back.

    NOT RECORDED at 2027: wheat for Bermuda in 2023, HTTP 200 with ``[]``, served at the
    United States in 2027, and the world's answer of 2023 served at 2027, where the test
    asserts what the run writes for each, not that PSD sends it (conventions §10, kind 3);
    the empty 404 of market year 1900 of every country served at HTTP 503, a form PSD was not
    recorded sending (conventions §10, kind 4).
    """
    replay_fixture(DATA, "no_data_valid_codes", url=US_2027)
    missing = recorded(ALL, "year_1900")
    respx_mock.get(ALL_2027).mock(return_value=httpx.Response(503, headers=missing.headers))
    replay_fixture(WORLD, "wheat_world_2023", url=WORLD_2027)
    listing(respx_mock, RELEASED)
    dated(replay_fixture)
    assert run(tmp_path) == 2
    assert sent(respx_mock) == SENT
    statuses = [
        load_fixture(fixture_path(tmp_path / "fixtures", wrapper, case)).response.status
        for wrapper, case in WRITTEN[4:]
    ]
    assert statuses == [200, 503, 200]
    lines = capsys.readouterr().out.splitlines()
    assert lines[5:8] == [
        f"{DATA}/wheat_us_2027: HTTP 200 with [], an empty answer, stated without a note",
        f"{ALL}/wheat_all_2027: HTTP 503, text/plain; charset=utf-8, 0 bytes, recorded as it "
        "came; the texts wait for the maintainer's word",
        f"{WORLD}/wheat_world_2027: HTTP 200 with 15 records, recorded as it came; the texts "
        "wait for the maintainer's word",
    ]
    assert lines[-2:] == [
        f"comes back to the maintainer: {ALL}/wheat_all_2027: HTTP 503, text/plain; "
        "charset=utf-8, 0 bytes",
        f"comes back to the maintainer: {WORLD}/wheat_world_2027: HTTP 200 with 15 records",
    ]


def test_an_answer_of_2023_that_dates_nothing_comes_back(
    replay_fixture: ReplayFixture,
    respx_mock: respx.MockRouter,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A redirect, which core's ``record`` refuses after its one request, writes no fixture,
    and an empty 404 holds no vintage; each is stated, and the run goes on.

    NOT RECORDED at 2023: the empty 404 of market year 1900 of the United States served at
    HTTP 301 with a ``Location``, a form PSD was not recorded sending (conventions §10, kind
    4), and the world's empty 404 of market year 1900 served at 2023, where the test asserts
    what the run writes for it, not that PSD sends it (conventions §10, kind 3).
    """
    missing = recorded(DATA, "unknown_year")
    moved = httpx.Response(301, headers=[*missing.headers, ("location", f"{US_2023}/moved")])
    respx_mock.get(US_2023).mock(return_value=moved)
    replay_fixture(WORLD, "year_1900", url=WORLD_2023)
    listing(respx_mock, RELEASED)
    replay_fixture(ALL, "wheat_all_2023")
    empty_404s(replay_fixture)
    assert run(tmp_path) == 2
    assert sent(respx_mock) == SENT, "the redirect is not followed"
    assert (DATA, "wheat_us_2023") not in written(tmp_path)
    lines = capsys.readouterr().out.splitlines()
    assert lines[2].startswith(f"{DATA}/wheat_us_2023: not recorded, GET ")
    assert "HTTP 301" in lines[2]
    assert lines[4] == (
        f"{WORLD}/wheat_world_2023: HTTP 404 with an empty body, no vintage to hold against the "
        "list"
    )
    assert lines[-2:] == [
        f"comes back to the maintainer: {DATA}/wheat_us_2023 was not recorded",
        f"comes back to the maintainer: {WORLD}/wheat_world_2023: HTTP 404 with an empty body, "
        "no vintage to hold against the list",
    ]
    rows = manifest(tmp_path)
    assert rows[1][2:6] == ["-", "-", "-", "-"]
    assert rows[1][6].startswith("not recorded: ")


def test_a_run_stops_at_a_request_that_fails_in_transit(
    replay_fixture: ReplayFixture,
    respx_mock: respx.MockRouter,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Nothing is sent after it, what came before stays written, and the folder is refused to
    a second run, which sends nothing (conventions §10, kind 4, as ``listing`` says)."""
    respx_mock.get(ALL_2023).mock(side_effect=httpx.ConnectError("connection refused"))
    listing(respx_mock, RELEASED)
    dated(replay_fixture)
    assert run(tmp_path) == 1
    assert sent(respx_mock) == SENT[:3]
    assert written(tmp_path) == sorted(WRITTEN[:2])
    assert capsys.readouterr().out.splitlines()[-1].startswith("stopped after 3 requests: ")
    with pytest.raises(SystemExit, match="holds a run already; nothing was sent"):
        run(tmp_path)
    assert sent(respx_mock) == SENT[:3], "a run that stopped is not sent again"


def test_a_run_never_passes_its_limit(
    replay_fixture: ReplayFixture,
    respx_mock: respx.MockRouter,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The limit is checked before each request (conventions §10, kind 4, as ``listing``
    says)."""
    monkeypatch.setattr(recorder, "LIMIT", 2)
    listing(respx_mock, RELEASED)
    dated(replay_fixture)
    assert run(tmp_path) == 1
    assert sent(respx_mock) == SENT[:2]
    last = capsys.readouterr().out.splitlines()[-1]
    assert last == "stopped after 2 requests: the limit of 2 requests, 2 sent"
