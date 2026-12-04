"""``scripts/probe_facts.py`` offline: its probes, its limit, its run, its stops and its reading.

The script reads, once each and without a key, PSD's regions on the backend document's host,
the headers of PSD Online's bulk file and USDA's page of the WASDE report, for whether the
second host answers without a key, when the file was last written and when a monthly release
comes (https://github.com/xippios/sdk-usda-psd/issues/29). These tests send nothing upstream:
the run is answered from memory, and the reading is held on texts the tests write.
"""

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from urllib.parse import urlsplit

import httpx
import pytest
import respx
from xippios.core.testing import FixtureResponse, fixture_path, load_fixture

from xippios.usda.psd._version import __version__

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "probe_facts.py"
FIXTURES = ROOT / "tests" / "fixtures"
PSD_CLIENT = f"xippios-usda-psd/{__version__} (+https://github.com/xippios)"
"""The User-Agent of this package's client, in core's one format (conventions §6)."""


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("probe_facts", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["probe_facts"] = module
    spec.loader.exec_module(module)
    return module


probe = load_script()
REGIONS, BULK_FILE, PAGE = (p.url for p in probe.PROBES)


def test_a_run_sends_three_requests_to_two_hosts_once_each() -> None:
    """The regions on the backend document's host and base path, the bulk file's headers and
    USDA's page of the WASDE report: 3 requests without a key, each sent once by core's
    ``send_once``, so 3 attempts."""
    assert probe.LIMIT == len(probe.PROBES) == 3
    assert [(p.method, urlsplit(p.url).hostname) for p in probe.PROBES] == [
        ("GET", "apps.fas.usda.gov"),
        ("HEAD", "apps.fas.usda.gov"),
        ("GET", "www.usda.gov"),
    ]
    assert {urlsplit(p.url).scheme for p in probe.PROBES} == {"https"}
    assert len({p.name for p in probe.PROBES}) == 3
    assert REGIONS == "https://apps.fas.usda.gov/OpenData/api/psd/regions"
    assert BULK_FILE.endswith("/psd_alldata_csv.zip")
    assert probe.PACE.per_minute == 30, "one request every two seconds"


def test_the_regions_probe_is_the_backend_documents_host_and_base_path() -> None:
    """The host and ``basePath`` that ``docs/upstream/openapi/backend-docs-v1.json`` names,
    with the path of ``PSDData_GetRegions`` that both documents list."""
    document = json.loads((ROOT / "docs/upstream/openapi/backend-docs-v1.json").read_text())
    base = f"{document['schemes'][0]}://{document['host']}{document['basePath']}"
    assert "/api/psd/regions" in document["paths"]
    assert base + "/api/psd/regions" == REGIONS


# The run, answered from memory.


def recorded(wrapper: str, case: str) -> FixtureResponse:
    return load_fixture(fixture_path(FIXTURES, wrapper, case)).response


LISTED = recorded("get_regions", "all")
"""PSD's regions, HTTP 200 with a JSON list, recorded on the portal document's host."""
COMMODITIES = recorded("get_commodities", "all")
"""PSD's commodities, HTTP 200 with a JSON list."""
MISSING = recorded("get_world_commodity_data_by_year", "year_1900")
"""Market year 1900 of the world: HTTP 404 with an empty body."""
MODIFIED = "Thu, 12 Nov 2026 17:03:41 GMT"
"""The ``Last-Modified`` the bulk file's headers carry here."""


class Hosts:
    """The three probes answered from memory, every request kept in order.

    NOT RECORDED at these URLs: the regions are answered with PSD's regions as recorded on
    the portal document's host, and the page with PSD's commodities, where each test asserts
    only what the run sends, keeps and prints of an answer, not that a host sends it
    (conventions §10, kind 3). The bulk file's headers are the recorded empty 404 of market
    year 1900 served at HTTP 200 with the headers of a file, ``Content-Type`` and
    ``Last-Modified`` replaced, and a redirect is that 404 served at 301 with a ``Location``,
    forms PSD was not recorded sending (conventions §10, kind 4).
    """

    def __init__(self, router: respx.MockRouter) -> None:
        self.sent: list[tuple[str, str]] = []
        self.moved: str | None = None
        self.breaks: str | None = None
        for host in ("https://apps.fas.usda.gov/", "https://www.usda.gov/"):
            router.route(url__startswith=host).mock(side_effect=self.answer)

    def answer(self, request: httpx.Request) -> httpx.Response:
        """The answer to ``request`` (conventions §10, kinds 3 and 4, as the class says)."""
        url = str(request.url)
        self.sent.append((request.method, url))
        if url == self.breaks:
            raise httpx.ConnectError("connection refused", request=request)
        if url == self.moved:
            headers = [*MISSING.headers, ("location", f"{url}.moved")]
            return httpx.Response(301, headers=headers, content=MISSING.content)
        if url == BULK_FILE:
            headers = [
                *((name, value) for name, value in MISSING.headers if name != "content-type"),
                ("content-type", "application/x-zip-compressed"),
                ("last-modified", MODIFIED),
            ]
            return httpx.Response(200, headers=headers)
        chosen = LISTED if url == REGIONS else COMMODITIES
        return httpx.Response(chosen.status, headers=chosen.headers, content=chosen.content)


@pytest.fixture
def hosts(respx_mock: respx.MockRouter) -> Hosts:
    """The hosts answered from memory (conventions §10, kinds 3 and 4, as ``Hosts`` says)."""
    return Hosts(respx_mock)


def test_a_run_sends_each_probe_once_without_a_key(
    hosts: Hosts,
    respx_mock: respx.MockRouter,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Three requests in the order of ``PROBES``, each with this package's User-Agent and no
    key, the regions with the JSON ``Accept`` the package's client sends."""
    assert probe.main(["--keep", str(tmp_path)]) == 0
    assert hosts.sent == [("GET", REGIONS), ("HEAD", BULK_FILE), ("GET", PAGE)]
    assert {call.request.headers["user-agent"] for call in respx_mock.calls} == {PSD_CLIENT}
    assert not any("x-api-key" in call.request.headers for call in respx_mock.calls)
    assert respx_mock.calls[0].request.headers["accept"] == "application/json"
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == (
        "sending at most 3 requests without a key to apps.fas.usda.gov and www.usda.gov, each "
        "once: 3 attempts at most"
    )
    assert lines[-1] == "sent 3 requests"


def test_each_answer_says_what_it_settles(
    hosts: Hosts, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The regions against the packaged list, with the gateway's quota headers or none, and
    the bulk file's ``Last-Modified``."""
    assert probe.main(["--keep", str(tmp_path)]) == 0
    lines = capsys.readouterr().out.splitlines()
    first = lines.index(f"GET {REGIONS}: HTTP 200, application/json; charset=utf-8, 742 bytes")
    assert lines[first + 1].endswith("quota headers: yes"), "the recording came from the gateway"
    assert lines[first + 2] == "  15 records, the same as the packaged list's 15"
    second = lines.index(f"HEAD {BULK_FILE}: HTTP 200, application/x-zip-compressed, 0 bytes")
    assert f"last-modified: {MODIFIED}" in lines[second + 1]
    third = lines.index(f"GET {PAGE}: HTTP 200, application/json; charset=utf-8, 3933 bytes")
    assert lines[third + 2 : third + 5] == [
        "  release: no sentence names it",
        "  time of day: no sentence names it",
        "  PSD: no sentence names it",
    ]


def test_every_answer_is_kept_as_it_came(hosts: Hosts, tmp_path: Path) -> None:
    """A body under the probe's name where one was read, the headers beside it without
    ``Set-Cookie``, and a line of the manifest for each probe, in order."""
    assert probe.main(["--keep", str(tmp_path)]) == 0
    rows = [
        line.split("\t")
        for line in (tmp_path / "manifest.tsv").read_text(encoding="utf-8").splitlines()
    ]
    assert [row[:4] for row in rows] == [[p.name, p.method, p.url, "200"] for p in probe.PROBES]
    for row in (rows[0], rows[2]):
        content = (tmp_path / row[0]).read_bytes()
        assert row[5:7] == [str(len(content)), hashlib.sha256(content).hexdigest()]
    assert rows[1][5:9] == ["-", "-", MODIFIED, "-"], "a HEAD keeps no body"
    assert not (tmp_path / probe.BULK_FILE.name).exists()
    headers = (tmp_path / f"{probe.BULK_FILE.name}.headers").read_text(encoding="utf-8")
    assert headers.splitlines()[0] == "HTTP 200"
    assert f"last-modified: {MODIFIED}" in headers.splitlines()
    assert all(row[9].endswith("Z") for row in rows)
    assert sorted(path.name for path in tmp_path.iterdir()) == [
        "manifest.tsv",
        "psd_alldata_csv.zip.headers",
        "regions.json",
        "regions.json.headers",
        "wasde-report.html",
        "wasde-report.html.headers",
    ], "nothing recorded as a fixture, nothing else written"


def test_a_redirect_is_stated_not_followed_and_the_run_goes_on(
    hosts: Hosts, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Core's ``send_once`` refuses a 3xx after its one request; the line names its status and
    its ``Location``, which the client's ``observe`` saw, nothing of its body is kept, and the
    next probe is sent (conventions §10, kind 4, as ``Hosts`` says)."""
    hosts.moved = BULK_FILE
    assert probe.main(["--keep", str(tmp_path)]) == 0
    assert [url for _method, url in hosts.sent] == [REGIONS, BULK_FILE, PAGE], "not followed"
    lines = capsys.readouterr().out.splitlines()
    assert f"HEAD {BULK_FILE}: HTTP 301, not followed, to {BULK_FILE}.moved" in lines
    rows = (tmp_path / "manifest.tsv").read_text(encoding="utf-8").splitlines()
    assert rows[1].split("\t")[3:9] == [
        "301",
        "text/plain; charset=utf-8",
        "-",
        "-",
        "-",
        f"{BULK_FILE}.moved",
    ]
    assert (tmp_path / f"{probe.BULK_FILE.name}.headers").read_text().startswith("HTTP 301\n")


def test_a_run_stops_at_a_request_that_fails_in_transit(
    hosts: Hosts, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nothing is sent after it, what came before stays, and the folder is refused to a second
    run, which sends nothing."""
    hosts.breaks = BULK_FILE
    assert probe.main(["--keep", str(tmp_path)]) == 1
    assert [url for _method, url in hosts.sent] == [REGIONS, BULK_FILE]
    assert capsys.readouterr().out.splitlines()[-1].startswith("stopped after 2 requests: ")
    assert len((tmp_path / "manifest.tsv").read_text(encoding="utf-8").splitlines()) == 1
    with pytest.raises(SystemExit, match="holds a run already; nothing was sent"):
        probe.main(["--keep", str(tmp_path)])
    assert len(hosts.sent) == 2, "a run that stopped is not sent again"


def test_a_run_never_passes_its_limit(
    hosts: Hosts,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The limit is checked before each request."""
    monkeypatch.setattr(probe, "LIMIT", 2)
    assert probe.main(["--keep", str(tmp_path)]) == 1
    assert [url for _method, url in hosts.sent] == [REGIONS, BULK_FILE]
    last = capsys.readouterr().out.splitlines()[-1]
    assert last == "stopped after 2 requests: the limit of 2 requests, 2 sent"


# The reading.


TEXT = b"""<html><head><title>WASDE Report</title><style>p { color: red }</style>
<script>var released = "12:00";</script></head>
<body><h1>World Agricultural Supply and Demand Estimates</h1>
<p>The report is released monthly at 12:00 p.m. Eastern Time. See the
<a href="/schedule">release schedule</a> for the dates.</p>
<p>The Foreign Agricultural Service updates its PSD database the same day. U.S. figures
come first.</p></body></html>"""
"""A page in the shape of a USDA page. It is an input of the test, not an answer from USDA
FAS PSD Online."""


def test_the_text_of_a_page_is_a_line_for_each_block_without_scripts_and_styles() -> None:
    """A heading is a line of its own, a link stays inside its line, and a paragraph's white
    space is collapsed. The page is an input of the test, not an answer from USDA FAS PSD
    Online."""
    assert probe.text_of(TEXT).splitlines() == [
        "WASDE Report",
        "World Agricultural Supply and Demand Estimates",
        "The report is released monthly at 12:00 p.m. Eastern Time. See the release schedule "
        "for the dates.",
        "The Foreign Agricultural Service updates its PSD database the same day. U.S. figures "
        "come first.",
    ]


def test_the_reading_names_the_sentences_of_each_fact() -> None:
    """At most three sentences a fact, in the page's order, each cut to its width; a fact that
    no sentence names has none. The texts are inputs of the test, not answers from USDA FAS
    PSD Online."""
    found = probe.sentences_naming(probe.text_of(TEXT))
    assert found["release"] == [
        "The report is released monthly at 12:00 p.m. Eastern Time.",
        "See the release schedule for the dates.",
    ]
    assert found["time of day"] == ["The report is released monthly at 12:00 p.m. Eastern Time."]
    assert found["PSD"] == [
        "The Foreign Agricultural Service updates its PSD database the same day."
    ]
    long = "Released " + "x" * 300 + "."
    assert probe.sentences_naming(long)["release"] == [long[: probe.WIDTH - 3] + "..."]
    assert probe.sentences_naming("Nothing here.") == {
        "release": [],
        "time of day": [],
        "PSD": [],
    }


def test_the_regions_line_holds_the_answer_against_the_packaged_list() -> None:
    """The same records, others, a JSON that is no list, and no JSON. Each body is an input of
    the test, not an answer from USDA FAS PSD Online."""
    assert probe.regions_line(LISTED.content) == "15 records, the same as the packaged list's 15"
    assert probe.regions_line(b"[]") == "0 records, not the same as the packaged list's 15"
    assert probe.regions_line(b"{}") == "JSON, but no list: dict"
    assert probe.regions_line(b"<html></html>") == "not JSON, so no regions"
