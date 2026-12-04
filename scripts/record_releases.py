"""Record wheat's release list again with the answers it dates, and a market year not yet released.

The wheat release list, ``tests/fixtures/get_data_release_info/wheat.json``, was recorded on
2026-10-28 cut to market years 1960 to 1978, so no replay test holds a data answer's
``meta.vintage`` against the list's record of its country and market year
(https://github.com/xippios/sdk-usda-psd/issues/24), and no recording shows what PSD answers
for a market year it has not released (https://github.com/xippios/sdk-usda-psd/issues/25). One
run records, in this order, each exchange one request of one wrapper's path:

1. the release list of wheat, ``PSDData_GetDataReleaseInfo``, cut to its last whole records
   within 200,000 bytes (``keep="last"``), the newest market years of a list ordered oldest
   first, in place of the recording of 2026-10-28;
2. to 4. wheat in market year 2023 for the United States, every country, cut to its first
   records within 200,000 bytes as before, and the world, in place of the recordings
   ``wheat_us_2023``, ``wheat_all_2023`` and ``wheat_world_2023``;
5. to 7. wheat in the market year after the newest that the recorded list names, on the same
   three forms, as ``wheat_us_<year>``, ``wheat_all_<year>`` and ``wheat_world_<year>``.

That is ``LIMIT``, 7 requests with the key in ``DATA_GOV_API_KEY``, which the run checks
before each request and never passes. Each goes through this package's client, with its key,
its pace of one request a second and the gateway's quota policy, and is recorded by core's
``record``: sent once, never retried, never answered from the cache nor stored in it, scrubbed
and written once (sdk-core ADR-0066, decisions 3 and 8). So a run makes at most 7 attempts.

What the run reads of each answer, once it is written:

- The release list: where the recorded cut holds no record of market year 2023, is not
  ordered by market year or is no list, its records are not the newest market years, and the
  run stops there, sending nothing more, since the answers of 2023 would have no record to be
  held against.
- An answer of 2023: its vintage, the latest ``calendarYear``-``month`` of its records,
  against the list: one country's against its record of market year 2023, every country's
  each country's against its own, and the world's against the latest of every country's. A
  vintage that differs, or an answer without records, is stated and comes back to the
  maintainer, and the run goes on.
- An answer of the year after: an empty 404 is PSD's answer for a market year without data,
  as for 1900, and confirms the texts that say so; HTTP 200 with ``[]`` is an empty answer,
  stated without a note; any other answer is recorded as it came and comes back to the
  maintainer.

A refusal of ``record`` after its request, a redirect or a body it cannot cut, writes no
fixture and is stated; the run goes on, but for the release list, where it stops. ``--keep
DIR`` runs it once: a line in ``manifest.tsv`` for each exchange as it is written, its
fixture, its path, the status, the content type, the records, the vintage, what it says and
the UTC time it came. The run stops at its limit and at a request that fails in transit or
that the quota policy refuses, and is not sent again: a folder that holds a manifest is
refused. It exits 0 where every answer is one the plan foresees, 1 where it stopped and 2
where an answer comes back to the maintainer. Run from the repository root, with the key in
the environment::

    uv run python scripts/record_releases.py --keep .local/record-releases
"""

import argparse
import dataclasses
import enum
import json
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from xippios.core import XippiosError
from xippios.core.testing import Fixture, fixture_path, record

from xippios.usda.psd._client import client
from xippios.usda.psd.params import (
    validate_commodity_code,
    validate_country_code,
    validate_market_year,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
"""Where the fixtures are written, in place, by default."""

WHEAT = "0410000"
"""Wheat, whose release list and answers of 2023 the package recorded before."""

YEAR = 2023
"""The market year whose answers are held against the release list."""

LIMIT = 7
"""The most requests a run sends, each once: the list, then three forms in two market years."""

CUT = 200_000
"""The most bytes of body kept of the release list and of every country's answer, as before."""

RELEASES = "get_data_release_info"
"""The release list's wrapper, the directory of its fixture ``wheat``."""


@dataclasses.dataclass(frozen=True)
class Form:
    """One of the three data forms, as its wrapper's path builds it.

    Attributes:
        wrapper: The wrapper, the directory of its fixtures.
        case: The case's name before the market year, e.g. ``"wheat_us"``.
        country: The ``countryCode`` of the path: ``"US"``, ``"all"`` or ``None`` for the
            world.
        cut: The most bytes of body kept, ``None`` for the whole body.
    """

    wrapper: str
    case: str
    country: str | None
    cut: int | None

    def path(self, year: int) -> str:
        """The request's path for ``year``, checked as the task checks it before a request."""
        commodity = validate_commodity_code(WHEAT)
        validate_market_year(year)
        if self.country is None:
            return f"/api/psd/commodity/{commodity}/world/year/{year}"
        country = self.country if self.country == "all" else validate_country_code(self.country)
        return f"/api/psd/commodity/{commodity}/country/{country}/year/{year}"


FORMS = (
    Form("get_country_commodity_data_by_year", "wheat_us", "US", None),
    Form("get_commodity_data_by_year", "wheat_all", "all", CUT),
    Form("get_world_commodity_data_by_year", "wheat_world", None, None),
)
"""The three data forms, each recorded in 2023 and in the year after the list's newest."""


class Kind(enum.Enum):
    """What an answer is, as the run reads it."""

    EMPTY_404 = "HTTP 404 with an empty body"
    EMPTY_LIST = "HTTP 200 with []"
    RECORDS = "HTTP 200 with records"
    OTHER = "another answer"


class Stop(Exception):
    """The run ends here: its limit, or a release list that holds no record of 2023."""


@dataclasses.dataclass(frozen=True)
class Listed:
    """What the recorded release list says.

    Attributes:
        releases: Each country's release of market year ``YEAR``, ``(year, month)``.
        newest: The newest market year the list names.
    """

    releases: dict[str, tuple[int, int]]
    newest: int


def month(release: tuple[int, int]) -> str:
    """A release as ``meta.vintage`` writes it, ``"YYYY-MM"``."""
    return f"{release[0]:04d}-{release[1]:02d}"


def kind_of(fixture: Fixture) -> tuple[Kind, list[dict[str, Any]]]:
    """What the recorded answer is, and its records where it holds a list of records."""
    response = fixture.response
    if response.status == 404 and not response.body.strip():
        return Kind.EMPTY_404, []
    if response.status == 200 and not response.body_base64:
        try:
            body = json.loads(response.body)
        except ValueError:
            body = None
        if body == []:
            return Kind.EMPTY_LIST, []
        if isinstance(body, list) and all(isinstance(row, dict) for row in body):
            return Kind.RECORDS, body
    return Kind.OTHER, []


def described(fixture: Fixture) -> str:
    """The answer in words: its status, its records or its content type and size."""
    response = fixture.response
    kind, records = kind_of(fixture)
    if kind is Kind.RECORDS:
        whole = f" of {response.original_count}, cut" if response.truncated else ""
        return f"HTTP 200 with {len(records)} records{whole}"
    if kind is not Kind.OTHER:
        return str(kind.value)
    media = dict(response.headers).get("content-type", "") or "no type"
    return f"HTTP {response.status}, {media}, {len(response.content)} bytes"


def listed_of(fixture: Fixture) -> Listed:
    """Market year 2023's release of each country and the newest market year, else ``Stop``.

    The cut keeps the last records of the list, its newest market years where it is ordered
    by market year, oldest first: a cut that is out of that order, or holds no record of 2023,
    is no ground for the answers of 2023.
    """
    kind, records = kind_of(fixture)
    if kind is not Kind.RECORDS:
        raise Stop(f"the release list answered {described(fixture)}, so it dates no answer")
    try:
        years = [int(row["marketYear"]) for row in records]
        releases = {
            str(row["countryCode"]): (int(row["releaseYear"]), int(row["releaseMonth"]))
            for row in records
            if int(row["marketYear"]) == YEAR
        }
    except (KeyError, TypeError, ValueError) as unread:
        raise Stop(f"the release list holds records the run cannot read: {unread!r}") from None
    if years != sorted(years):
        raise Stop(
            "the recorded release list is not ordered by market year, so its cut need not "
            "hold the newest market years"
        )
    if not releases:
        raise Stop(
            f"the recorded release list holds market years {years[0]} to {years[-1]}, no "
            f"record of {YEAR}"
        )
    return Listed(releases=releases, newest=years[-1])


def revised(records: list[dict[str, Any]]) -> dict[str, tuple[int, int]]:
    """The latest ``calendarYear``-``month`` of each country's records."""
    latest: dict[str, tuple[int, int]] = {}
    for row in records:
        country = str(row["countryCode"])
        release = (int(row["calendarYear"]), int(row["month"]))
        latest[country] = max(latest.get(country, release), release)
    return latest


def differences(form: Form, records: list[dict[str, Any]], listed: Listed) -> list[str]:
    """Where the answer's vintage differs from the list's record; none where it is held."""
    latest = revised(records)
    if form.country is None:
        vintage, expected = max(latest.values()), max(listed.releases.values())
        if vintage == expected:
            return []
        return [f"the world answers {month(vintage)}, the list's newest is {month(expected)}"]
    found = []
    for country, release in latest.items():
        record_of = listed.releases.get(country)
        if record_of is None:
            found.append(f"{country} answers {month(release)}, the list holds no record of it")
        elif record_of != release:
            found.append(f"{country} answers {month(release)}, the list {month(record_of)}")
    return found


def say(line: str) -> None:
    """Print the line at once, so that a run that stops leaves what it wrote."""
    print(line, flush=True)  # noqa: T201


class Run:
    """One networked run: where it writes, the requests it has sent and what comes back.

    Attributes:
        fixtures: The root the fixtures are written under.
        directory: Where the manifest is written.
        sent: The requests sent so far.
        back: Each answer that comes back to the maintainer, in words.
    """

    def __init__(self, fixtures: Path, directory: Path) -> None:
        self.fixtures = fixtures
        self.directory = directory
        self.sent = 0
        self.back: list[str] = []

    def record(
        self, wrapper: str, case: str, path: str, *, cut: int | None, keep: Literal["first", "last"]
    ) -> Fixture | None:
        """Record one exchange once, or ``None`` where ``record`` refused it after the request.

        The limit is checked before the request.
        """
        if self.sent >= LIMIT:
            raise Stop(f"the limit of {LIMIT} requests, {self.sent} sent")
        self.sent += 1
        try:
            return record(
                client, path, fixture_path(self.fixtures, wrapper, case), max_bytes=cut, keep=keep
            )
        except ValueError as refused:
            self.write(f"{wrapper}/{case}.json", path, None, "-", f"not recorded: {refused}")
            say(f"{wrapper}/{case}: not recorded, {refused}")
            return None

    def write(self, name: str, path: str, fixture: Fixture | None, vintage: str, says: str) -> None:
        """The exchange's line of the manifest."""
        came = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        if fixture is None:
            status, media, rows = "-", "-", "-"
        else:
            kind, records = kind_of(fixture)
            status = str(fixture.response.status)
            media = dict(fixture.response.headers).get("content-type", "") or "-"
            rows = str(len(records)) if kind is Kind.RECORDS else "0"
        row = (name, path, status, media, rows, vintage, says, came)
        with (self.directory / "manifest.tsv").open("a", encoding="utf-8") as manifest:
            manifest.write("\t".join(row) + "\n")

    def release_list(self) -> Listed:
        """Record the release list, cut to its newest market years, and read it."""
        path = f"/api/psd/commodity/{validate_commodity_code(WHEAT)}/dataReleaseDates"
        fixture = self.record(RELEASES, "wheat", path, cut=CUT, keep="last")
        if fixture is None:
            raise Stop("the release list was not recorded, so it dates no answer")
        try:
            listed = listed_of(fixture)
        except Stop as stop:
            self.write(f"{RELEASES}/wheat.json", path, fixture, "-", f"stopped: {stop}")
            raise
        says = f"{len(listed.releases)} countries in {YEAR}, the newest market year {listed.newest}"
        self.write(f"{RELEASES}/wheat.json", path, fixture, "-", says)
        say(f"{RELEASES}/wheat: {described(fixture)}, {says}")
        return listed

    def dated(self, form: Form, listed: Listed) -> None:
        """Record ``form`` in 2023, in place, and hold its vintage against the list."""
        case, path = f"{form.case}_{YEAR}", form.path(YEAR)
        fixture = self.record(form.wrapper, case, path, cut=form.cut, keep="first")
        if fixture is None:
            self.back.append(f"{form.wrapper}/{case} was not recorded")
            return
        kind, records = kind_of(fixture)
        if kind is not Kind.RECORDS:
            says = f"{described(fixture)}, no vintage to hold against the list"
            self.back.append(f"{form.wrapper}/{case}: {says}")
            self.write(f"{form.wrapper}/{case}.json", path, fixture, "-", says)
            say(f"{form.wrapper}/{case}: {says}")
            return
        try:
            vintage = month(max(revised(records).values()))
            found = differences(form, records, listed)
        except (KeyError, TypeError, ValueError) as unread:
            says = f"records the run cannot read: {unread!r}"
            self.back.append(f"{form.wrapper}/{case}: {says}")
            self.write(f"{form.wrapper}/{case}.json", path, fixture, "-", says)
            say(f"{form.wrapper}/{case}: {described(fixture)}, {says}")
            return
        if found:
            says = f"the vintage differs from the list: {'; '.join(found)}"
            self.back.append(f"{form.wrapper}/{case}: {says}")
        else:
            says = f"vintage {vintage}, as the list's records of {YEAR}"
        self.write(f"{form.wrapper}/{case}.json", path, fixture, vintage, says)
        say(f"{form.wrapper}/{case}: {described(fixture)}, {says}")

    def unreleased(self, form: Form, year: int) -> None:
        """Record ``form`` in ``year``, the market year after the list's newest."""
        case, path = f"{form.case}_{year}", form.path(year)
        fixture = self.record(form.wrapper, case, path, cut=form.cut, keep="first")
        if fixture is None:
            self.back.append(f"{form.wrapper}/{case} was not recorded")
            return
        kind, _ = kind_of(fixture)
        if kind is Kind.EMPTY_404:
            says = "PSD's answer for a market year without data, as for 1900"
        elif kind is Kind.EMPTY_LIST:
            says = "an empty answer, stated without a note"
        else:
            says = "recorded as it came; the texts wait for the maintainer's word"
            self.back.append(f"{form.wrapper}/{case}: {described(fixture)}")
        self.write(f"{form.wrapper}/{case}.json", path, fixture, "-", says)
        say(f"{form.wrapper}/{case}: {described(fixture)}, {says}")


def main(argv: Sequence[str] | None = None) -> int:
    """Run once, writing the fixtures and the manifest; a line each."""
    parser = argparse.ArgumentParser(description="Record wheat's release list and its answers.")
    parser.add_argument(
        "--keep", type=Path, required=True, help="run once, writing the manifest in this folder"
    )
    parser.add_argument(
        "--fixtures", type=Path, default=FIXTURES, help="where the fixtures are written"
    )
    args = parser.parse_args(argv)
    args.keep.mkdir(parents=True, exist_ok=True)
    try:
        (args.keep / "manifest.tsv").touch(exist_ok=False)
    except FileExistsError:
        raise SystemExit(f"{args.keep} holds a run already; nothing was sent") from None
    say(
        f"sending at most {LIMIT} requests with the key to {client.config.base_url} through "
        f"xippios-usda-psd's client, each once by core's record: {LIMIT} attempts at most"
    )
    run = Run(args.fixtures, args.keep)
    try:
        listed = run.release_list()
        for form in FORMS:
            run.dated(form, listed)
        for form in FORMS:
            run.unreleased(form, listed.newest + 1)
    except (Stop, XippiosError) as error:
        say(f"stopped after {run.sent} requests: {error}")
        return 1
    say(f"sent {run.sent} requests")
    for line in run.back:
        say(f"comes back to the maintainer: {line}")
    return 2 if run.back else 0


if __name__ == "__main__":
    sys.exit(main())
