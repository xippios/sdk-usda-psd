"""Read, without a key, three facts of PSD that no page of the snapshot states.

The backend's document, ``docs/upstream/openapi/backend-docs-v1.json``, names a second host for
PSD's API, ``apps.fas.usda.gov`` under ``/OpenData``, beside the portal document's
``api.fas.usda.gov`` that the package sends its key to. No page of the snapshot says whether
the second host answers without a key, when PSD Online's bulk file was last written, or on
which day and at which time PSD releases each month
(https://github.com/xippios/sdk-usda-psd/issues/29). One run sends the three requests of
``PROBES``, once each:

- ``GET`` of the smallest list, the regions, on the second host, without a key;
- ``HEAD`` of PSD Online's bulk file ``psd_alldata_csv.zip``, its headers alone, for its
  ``Last-Modified``;
- ``GET`` of USDA's page of the WASDE report, for the day and time of a monthly release.

That is ``LIMIT``, 3 requests without a key, to two hosts, apps.fas.usda.gov and
www.usda.gov. Each is sent by core's ``send_once`` through a client of this package's name
that holds no key, paced one request every two seconds, as the snapshot's capture paces its
pages: once, never retried, and no redirect followed (sdk-core ADR-0066, decision 3). So a
run makes at most 3 attempts. A redirect is a result: ``send_once`` refuses it after its one
request, the line states its status and the ``Location`` it names, which the client's
``observe`` saw, and the run goes on to the next probe, as it does after an error's answer,
since one answer says nothing of another's.

The run records no fixture and writes nothing under ``docs/upstream/``. ``--keep DIR`` runs it
once: each answer is written to DIR as it arrives, its body under the probe's name and its
status and headers beside it in ``<name>.headers``, ``Set-Cookie`` left out, with its line in
``manifest.tsv``: the name, the method, the URL, the status, the content type, the bytes, the
sha256, the ``Last-Modified`` and the ``Location`` it names, and the UTC time it came. For
the regions it says whether the answer holds the packaged list's records, and for the page
it prints the sentences of its text that name a release, a time of day or PSD, at most three
of each (``FACTS``), as a guide to the page, which a reader reads whole before a note says
what it states. The run stops at a request that fails in transit and is not sent again: a
folder that holds a manifest is refused. Run from the repository root::

    uv run python scripts/probe_facts.py --keep .local/probe-facts
"""

import argparse
import dataclasses
import hashlib
import json
import re
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path

import httpx
from xippios.core import AsyncClient, ClientConfig, PackagedList, RateLimit, XippiosError
from xippios.core.testing import send_once

from xippios.usda.psd._client import SOURCE
from xippios.usda.psd._version import __version__
from xippios.usda.psd.params import PACKAGE


@dataclasses.dataclass(frozen=True)
class Probe:
    """One request a run sends.

    Attributes:
        name: The file its answer is kept in, e.g. ``"regions.json"``.
        method: ``"GET"``, or ``"HEAD"`` for the headers alone.
        url: Its URL.
        what: What it is read for.
    """

    name: str
    method: str
    url: str
    what: str


REGIONS = Probe(
    "regions.json",
    "GET",
    "https://apps.fas.usda.gov/OpenData/api/psd/regions",
    "whether the backend document's host and base path answer PSD's regions without a key",
)
BULK_FILE = Probe(
    "psd_alldata_csv.zip",
    "HEAD",
    "https://apps.fas.usda.gov/psdonline/downloads/psd_alldata_csv.zip",
    "the Last-Modified of PSD Online's bulk file, its headers alone",
)
PAGE = Probe(
    "wasde-report.html",
    "GET",
    "https://www.usda.gov/about-usda/general-information/staff-offices/office-chief-economist/"
    "commodity-markets/wasde-report",
    "USDA's page of the WASDE report: the day and time of a monthly release, and whether it "
    "names PSD",
)
PROBES = (REGIONS, BULK_FILE, PAGE)
"""The requests a run sends, each once, in this order."""

LIMIT = 3
"""The most requests a run sends, one for each probe."""

PACE = RateLimit(per_minute=30, burst=1)
"""One request every two seconds, the pace of the snapshot's capture."""

JSON = {"Accept": "application/json"}
"""The header the package's client sends, which the regions' request sends too."""

FACTS = {
    "release": re.compile(r"\breleas(?:e|ed|es)\b|\bschedule\b", re.IGNORECASE),
    "time of day": re.compile(
        r"\b\d{1,2}(?::\d{2})?\s*[ap]\.?m\.?|\bnoon\b|\bEastern\b|\b(?:ET|EST|EDT)\b",
        re.IGNORECASE,
    ),
    "PSD": re.compile(
        r"\bPSD\b|Production, Supply,? and Distribution|Foreign Agricultural Service",
        re.IGNORECASE,
    ),
}
"""What a sentence names for each fact the page is read for."""

SHOWN = 3
"""The most sentences a page's line shows for one fact."""

WIDTH = 240
"""The most characters of a sentence shown, the rest cut."""

KEPT_HEADERS = ("content-type", "content-length", "last-modified", "etag", "location", "via")
"""The headers each answer's line names where it carries them."""

LEFT_OUT = frozenset({"set-cookie"})
"""The headers a kept answer's ``.headers`` file leaves out."""


class Stop(Exception):
    """The run ends here: its limit."""


SKIPPED = frozenset({"script", "style"})
"""The elements whose content is no text of the page."""

INLINE = frozenset(
    {"a", "abbr", "b", "code", "em", "font", "i", "small", "span", "strong", "sub", "sup", "u"}
)
"""The elements that stand inside a line of text; every other element ends a line, so that a
heading or a cell is no part of the sentence after it."""

SENTENCE_END = re.compile(r"\n|(?<!a\.m\.)(?<!p\.m\.)(?<!U\.S\.)(?<=[.!?])\s+")
"""Where a sentence ends: at a line's end, or after a full stop, a question or an exclamation
mark followed by white space, but for those of ``a.m.``, ``p.m.`` and ``U.S.``."""


class _Text(HTMLParser):
    """The text of an HTML page, a line for each block, without scripts and styles."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[list[str]] = [[]]
        self.skipping = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in SKIPPED:
            self.skipping += 1
        elif tag not in INLINE:
            self.blocks.append([])

    def handle_endtag(self, tag: str) -> None:
        if tag in SKIPPED:
            self.skipping = max(0, self.skipping - 1)
        elif tag not in INLINE:
            self.blocks.append([])

    def handle_data(self, data: str) -> None:
        if not self.skipping:
            self.blocks[-1].append(data)


def text_of(content: bytes) -> str:
    """The page's text, a line for each block, its tags left out and its white space collapsed."""
    parser = _Text()
    parser.feed(content.decode("utf-8", errors="replace"))
    parser.close()
    lines = (" ".join(" ".join(block).split()) for block in parser.blocks)
    return "\n".join(line for line in lines if line)


def sentences_naming(text: str) -> dict[str, list[str]]:
    """For each fact of ``FACTS``, the first ``SHOWN`` sentences of ``text`` that name it."""
    sentences = SENTENCE_END.split(text)
    found: dict[str, list[str]] = {}
    for fact, pattern in FACTS.items():
        named = [sentence for sentence in sentences if pattern.search(sentence)]
        found[fact] = [
            sentence if len(sentence) <= WIDTH else sentence[: WIDTH - 3] + "..."
            for sentence in named[:SHOWN]
        ]
    return found


def regions_line(content: bytes) -> str:
    """Whether an answer of the regions holds the packaged list's records, as packaged."""
    try:
        records = json.loads(content)
    except ValueError:
        return "not JSON, so no regions"
    packaged = PackagedList.load(PACKAGE, "regions").records
    if not isinstance(records, list):
        return f"JSON, but no list: {type(records).__name__}"
    same = "the same as" if records == packaged else "not the same as"
    return f"{len(records)} records, {same} the packaged list's {len(packaged)}"


def say(line: str) -> None:
    """Print the line at once, so that a run that stops leaves what it read."""
    print(line, flush=True)  # noqa: T201


class Run:
    """One networked run: its folder, its client, the requests it has sent and the last answer.

    Attributes:
        directory: Where each answer is written as it arrives.
        client: The client that sends each probe's request, holding no key.
        sent: The requests sent so far.
        seen: The answers the client's ``observe`` saw for the request in hand, a redirect's
            among them.
    """

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.sent = 0
        self.seen: list[httpx.Response] = []
        config = ClientConfig(
            source=SOURCE,
            version=__version__,
            base_url="https://apps.fas.usda.gov",
            rate_limit=PACE,
            observe=self.observe,
        )
        self.client = AsyncClient(config)

    def observe(self, response: httpx.Response) -> None:
        """Keep the answer as it came from the wire, before ``send_once`` reads or refuses it."""
        self.seen.append(response)

    def read(self, probe: Probe) -> None:
        """Send the probe's request once, keep its answer and print what it says.

        A redirect is not followed: core's ``send_once`` refuses it after the request, and the
        line names its status and its ``Location``, its body not kept.
        """
        if self.sent >= LIMIT:
            raise Stop(f"the limit of {LIMIT} requests, {self.sent} sent")
        self.sent += 1
        self.seen.clear()
        headers = JSON if probe is REGIONS else None
        try:
            response = send_once(
                self.client, probe.url, method=probe.method, headers=headers, auth=None
            )
        except ValueError as refused:
            if not self.seen:
                say(f"{probe.method} {probe.url}: not kept, {refused}")
                return
            seen = self.seen[-1]
            self.keep(probe, seen, content=None)
            location = seen.headers.get("location", "") or "no Location"
            status = seen.status_code
            say(f"{probe.method} {probe.url}: HTTP {status}, not followed, to {location}")
            return
        content = response.content
        self.keep(probe, response, content=None if probe.method == "HEAD" else content)
        media = response.headers.get("content-type", "") or "-"
        status, size = response.status_code, len(content)
        say(f"{probe.method} {probe.url}: HTTP {status}, {media}, {size} bytes")
        named = [
            f"{name}: {response.headers[name]}" for name in KEPT_HEADERS if name in response.headers
        ]
        gateway = "x-ratelimit-limit" in response.headers
        named.append(f"quota headers: {'yes' if gateway else 'none'}")
        say(f"  {'; '.join(named)}")
        if response.status_code != 200:
            return
        if probe is REGIONS:
            say(f"  {regions_line(content)}")
        if probe is PAGE:
            for fact, sentences in sentences_naming(text_of(content)).items():
                if not sentences:
                    say(f"  {fact}: no sentence names it")
                for sentence in sentences:
                    say(f"  {fact}: {sentence}")

    def keep(self, probe: Probe, response: httpx.Response, *, content: bytes | None) -> None:
        """Write the answer's headers, its body where one was read, and its manifest line.

        ``content`` is ``None`` for a redirect, whose body is not kept, and for ``HEAD``,
        which has none.
        """
        came = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        lines = [f"HTTP {response.status_code}"] + [
            f"{name}: {value}"
            for name, value in response.headers.multi_items()
            if name.lower() not in LEFT_OUT
        ]
        (self.directory / f"{probe.name}.headers").write_text(
            "\n".join(lines) + "\n", encoding="utf-8"
        )
        if content is not None:
            (self.directory / probe.name).write_bytes(content)
        row = (
            probe.name,
            probe.method,
            probe.url,
            response.status_code,
            response.headers.get("content-type", "") or "-",
            "-" if content is None else len(content),
            "-" if content is None else hashlib.sha256(content).hexdigest(),
            response.headers.get("last-modified", "") or "-",
            response.headers.get("location", "") or "-",
            came,
        )
        with (self.directory / "manifest.tsv").open("a", encoding="utf-8") as manifest:
            manifest.write("\t".join(str(value) for value in row) + "\n")


def main(argv: Sequence[str] | None = None) -> int:
    """Run once, keeping every answer in the folder ``--keep`` names; a line each."""
    parser = argparse.ArgumentParser(description="Read three facts of PSD without a key.")
    parser.add_argument(
        "--keep", type=Path, required=True, help="run once, keeping every answer in this folder"
    )
    args = parser.parse_args(argv)
    args.keep.mkdir(parents=True, exist_ok=True)
    try:
        (args.keep / "manifest.tsv").touch(exist_ok=False)
    except FileExistsError:
        raise SystemExit(f"{args.keep} holds a run already; nothing was sent") from None
    say(
        f"sending at most {LIMIT} requests without a key to apps.fas.usda.gov and "
        f"www.usda.gov, each once: {LIMIT} attempts at most"
    )
    run = Run(args.keep)
    try:
        for probe in PROBES:
            run.read(probe)
    except (Stop, XippiosError) as error:
        say(f"stopped after {run.sent} requests: {error}")
        return 1
    say(f"sent {run.sent} requests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
