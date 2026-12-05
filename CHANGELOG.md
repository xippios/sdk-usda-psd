# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/) (pre-1.0: breaking changes bump the minor).

## [0.6.0] - 2026-12-05

### Added

- `get_data` takes `since`, a release month `"YYYY-MM"` as `meta.vintage` writes it, and keeps
  the records that a later release revised, so a caller who stored a vintage fetches what
  changed in one call. `meta.vintage` stays the newest release of the whole answer, also where
  `since` keeps no record, and a text of another form, `"2026-9"` say, is refused before the
  request. (sdk-core ADR-0052, sdk-core ADR-0061,
  https://github.com/xippios/sdk-usda-psd/issues/39)

### Changed

- The module docstring of `api.get_commodity_data_by_year` dates no answer of PSD and cites
  the note "Every country at once" of `docs/upstream/OBSERVED.md` for the answer's size.
  (https://github.com/xippios/sdk-usda-psd/issues/88)
- The docstrings of `models.py` date no fixture's recording, which each fixture's
  `recorded_at` carries. (https://github.com/xippios/sdk-usda-psd/issues/85)
- The `end_year` argument of `usda_psd_get_time_series` says in the tool's input schema, in
  words of its own, what PSD answers for a market year it has not released, and names no file
  of the repository, which an agent over MCP cannot open.
  (https://github.com/xippios/sdk-usda-psd/issues/84)
- The nightly live run asks `get_data` for wheat where PSD answers empty, in market year 1900,
  for Bermuda in 2023 and in the market year after the release list's newest, and for every
  country in 2023, so a change of an empty answer fails it and the run sends 16 requests where it
  sent 12. `CLAUDE.md` states what PSD answers for a market year it has not released, the series'
  release list and its counts, `since`, the release's day and the names cut at 30 characters.
  (https://github.com/xippios/sdk-usda-psd/issues/25)
- `docs/upstream/OBSERVED.md` notes that no page read states the day or the time of a PSD
  release, the WASDE calendar naming neither PSD nor FAS, so `meta.published_at` stays empty,
  and that the backend document's host refuses a request without a key, a host the package
  never reads. (https://github.com/xippios/sdk-usda-psd/issues/29)
- The note of `docs/upstream/OBSERVED.md` that a data record names the release that last
  revised it is held by replay tests on recordings of one run, wheat 2023 for one country,
  every country and the world against the release list, now cut to its newest market years.
  (https://github.com/xippios/sdk-usda-psd/issues/24)
- The note of `get_data` and `get_world_data` on PSD's empty 404 no longer says that a market
  year PSD has not released answers alike: such a year, 2027, was recorded answering the empty
  list on every data form, which takes no note. `docs/upstream/OBSERVED.md` records that
  answer under "A market year not released answers the empty list".
  (https://github.com/xippios/sdk-usda-psd/issues/25)
- `docs/upstream/OBSERVED.md`, which the README's `## Documents` now lists, notes that PSD's
  countries list stops every name at 30 characters, three of the four that long cut short, so
  `list_countries` and `meta.names` give `"Union of Soviet Socialist Repu"` as PSD sends it.
  (https://github.com/xippios/sdk-usda-psd/issues/29)

### Breaking

- `get_time_series` reads the commodity's release list before its first data request and
  refuses a range that ends past the list's newest market year with `NotFoundError` naming
  that year, and every range where the list names none, where it answered the range before
  with the unreleased years passed over. PSD answers a market year it has not released with
  the empty list, as it answers one without data, so a series cannot tell the two apart. One
  call now sends one request more, at most 101, and 25 over MCP. (sdk-core ADR-0041,
  https://github.com/xippios/sdk-usda-psd/issues/25)

## [0.5.0] - 2026-11-28

### Added

- The answers are kept in core's response cache for 300 s, every path alike, an expired answer
  dropped and the bodies held under a bound of bytes, so a second read of a data answer, of
  the release list or of a market year of the series within that time sends no request.
  (https://github.com/xippios/sdk-core/issues/479,
  https://github.com/xippios/sdk-usda-psd/issues/23)
- The answers of `get_data`, `get_world_data`, `get_release_dates` and `get_time_series` name
  the codes asked for and the commodities, countries, attributes and units of their rows in
  `meta.names`, `{"country_code": {"CN": "Comoros"}}`, an answer without rows too, and
  `list_countries` names the regions of its rows. A code of a row that its packaged list lacks,
  the world's `00` and the region `R15`, is said in `meta.notes` and left out of the names,
  while an `R15` that `list_countries` is asked for stands there by its code.
  (https://github.com/xippios/sdk-core/issues/478,
  https://github.com/xippios/sdk-usda-psd/issues/21)
- The MCP tools `usda_psd_get_data` and `usda_psd_get_release_dates` take `offset`, the rows
  already shown: a cut answer's note ends with `continue with offset=<n>`, and each
  continuation runs the task again, which core's response cache answers.
  (sdk-core ADR-0047, https://github.com/xippios/sdk-usda-psd/issues/31)
- `get_time_series` names its market years in `meta.notes`, each answered one with its count
  of rows, in the order of the rows, and each passed over: one PSD holds no data for, or whose
  answer holds no record of the attributes asked for.
  (https://github.com/xippios/sdk-core/issues/478,
  https://github.com/xippios/sdk-usda-psd/issues/26)

### Changed

- `list_countries` names the region asked for in `meta.names` on every answer, one that keeps
  no country too, by PSD's regions list, and `R15`, which that list lacks, by its code alone.
  A refusal of a region code shows `R15` among the closest codes by its code, since the
  package builds no name of its own. (sdk-core ADR-0060, sdk-core ADR-0067,
  https://github.com/xippios/sdk-usda-psd/issues/65)
- The note of an empty answer of `get_data` and `get_world_data` for a market year without data
  names the MCP tool `usda_psd_get_release_dates` beside the task `get_release_dates`, so an
  agent over MCP reads the tool to call. (sdk-core ADR-0041,
  https://github.com/xippios/sdk-usda-psd/issues/68)
- The docstring of `get_time_series`, and with it the input schema of the MCP tool
  `usda_psd_get_time_series`, says under `end_year` that a market year PSD has not released is
  expected to answer its empty 404 and is passed over in `meta.notes`, still costing its
  request. Under `attribute_id` it says that the package keeps the records of the ids asked for
  after each fetch, since PSD's data operations take no attribute. (sdk-core ADR-0061,
  https://github.com/xippios/sdk-usda-psd/issues/66)
- The README's `## Scope` states what of PSD the package wraps and what it leaves out: all
  nine operations of the snapshot, read as JSON, with every path parameter an argument of a
  task, XML the one documented choice that a caller cannot make, and PSD Online's
  downloadable files outside the API's documentation. The notes on what PSD does but never
  documents stand in `docs/upstream/OBSERVED.md`, each with its probe.
  (https://github.com/xippios/sdk-usda-psd/issues/55)
- A market year that is no whole number, a float such as `2023.5` or `2023.0` or a text, is
  refused with `InvalidRequestError` before any request, and the refusal names the argument it
  came in, `start_year` and `end_year` of `get_time_series` among them. A float passed the
  range check and reached the request's path, and a text raised a bare `TypeError`.
  (https://github.com/xippios/sdk-usda-psd/issues/27)
- `get_release_dates` sets `meta.vintage` to the newest release of the whole list,
  `"YYYY-MM"` as the data tasks write it, also where `market_year`, `country_code` or `since`
  keep no record, where it left it empty, so a stored vintage passed as `since` polls for a
  newer release with one request. (https://github.com/xippios/sdk-usda-psd/issues/55)
- A cut answer of the MCP tool `usda_psd_get_time_series` shows the newest rows, oldest first,
  where it showed the oldest, and its note names the rows shown and the most that one call
  sends on the MCP server, 24 requests and 96 attempts with retries.
  (sdk-core ADR-0047, https://github.com/xippios/sdk-usda-psd/issues/55)
- The descriptions of `usda_psd_get_time_series` and `usda_psd_get_data` are their tasks'
  docstrings before `Args:`, each under 1,000 characters, and the text of each argument stands
  in the tool's input schema. (https://github.com/xippios/sdk-core/issues/485)
- PSD's empty HTTP 404 off a data path, or without `text/plain`, is a `NotFoundError` that
  names the request, its method and its path, and says that the request is wrong, where it
  said that PSD had no data for the path. (https://github.com/xippios/sdk-usda-psd/issues/50)
- The refusal before a request into api.data.gov's spent quota, which the package shares with
  every source that reads `DATA_GOV_API_KEY`, says `quota spent (` with the gateway's name as
  its source and no longer names the key's variable. The gateway now comes from
  `xippios-usda-fas`. (https://github.com/xippios/sdk-core/issues/485)
- Every refusal of a call as given says `Nothing was sent.` after its first sentence: an
  unknown code, a market year that is not four digits, a `since` that is not a release month, a
  region code that is not text, a series that starts before 1960 or runs backwards, and the MCP
  adapter's refusal of an argument. The attribute ids are checked by one call of
  xippios-core's `check`, in its wording, which names the first id it refuses, the integer to
  pass for a text of digits and refuses an empty list. The refusals' classes are unchanged.
  (https://github.com/xippios/sdk-core/issues/481,
  https://github.com/xippios/sdk-usda-psd/issues/30)
- `meta.retrieved_at` of `get_data`, `get_world_data`, `get_release_dates` and
  `get_time_series` is the client's time of the answer, the time its entry was stored where
  core's cache answers it and the oldest of the market years that `get_time_series` puts
  together, where it read the time the answer's metadata was made.
  (https://github.com/xippios/sdk-core/issues/479)
- `get_time_series` fetches its market years by xippios-core's `fetch_periods`: a request after
  the first that fails raises its error, its class kept, naming the market years answered
  before it by their count, the first and the last, and the task returns nothing.
  (https://github.com/xippios/sdk-core/issues/315,
  https://github.com/xippios/sdk-usda-psd/issues/32)

### Breaking

- 0.5.0 is the first release of the package that installs beside `xippios-usda-fas` 0.1.0, and it
  bundles the adoption of that package and of xippios-core 0.5.0 with the package's own changes.
  From 2026-11-26, when `xippios-usda-fas` 0.1.0 reached PyPI, until this release, the latest of
  the two did not install together, since 0.4.0 requires xippios-core 0.4 and `xippios-usda-fas`
  requires 0.5, a window that the release accepts. (sdk-core ADR-0039,
  https://github.com/xippios/sdk-usda-psd/issues/55)
- The arguments that identify a record stay positional in the order of upstream's path, and
  every optional filter and every argument of the package's own is keyword-only:
  `get_data(commodity_code, market_year, *, country_code=None)`, `get_time_series(commodity_code,
  country_code, *, start_year, end_year, attribute_id=None)`, `get_release_dates(commodity_code,
  *, market_year=None, country_code=None, since=None)`, `list_countries(*, region_code=None,
  search=None)`, `list_commodities(*, search=None)` and `list_commodity_attributes(*,
  search=None)`. A call that passes one of them by position fails with `TypeError`, and over
  MCP and HTTP nothing changes. (https://github.com/xippios/sdk-usda-esr/issues/60)
- The package depends on `xippios-core~=0.5.0`, its extras likewise, and on
  `xippios-usda-fas~=0.1.0`, is updated to sdk-template v0.5.0 and applies conventions 1.30.
  (https://github.com/xippios/sdk-usda-psd/issues/55)
- `get_balance_sheet` leaves, with its MCP tool, its route and the models `BalanceSheet`
  and `BalanceSheetEntry`, by the boundary of a source package: a task that pivots records
  into a shape and keys of the package's own is not the package's. A caller reads the same
  records from `get_data` with a country. (sdk-core ADR-0060,
  https://github.com/xippios/sdk-usda-psd/issues/55)
- `get_latest_release` leaves, with its MCP tool and its route, by the boundary of a source
  package: a task that picks the newest release for the caller is not the package's. A caller
  polls with `get_release_dates(commodity_code, since=...)` and picks the newest records of
  the list itself. (sdk-core ADR-0060, https://github.com/xippios/sdk-usda-psd/issues/55)
- `get_top_countries` leaves, with its MCP tool, its route, `tasks.GROUPINGS` and
  `params.country_regions`, by the boundary of a source package: a task that ranks records for
  the caller is not the package's. A caller reads the same records from `get_data` for every
  country and ranks them itself. (sdk-core ADR-0060,
  https://github.com/xippios/sdk-usda-psd/issues/55)
- `get_data` and `get_world_data` answer a market year that PSD holds no data for, its HTTP
  404 with an empty body, with the empty list and a note in `meta.notes` that names PSD's
  answer and points to `get_release_dates`, and send no second request, where they raised
  `NoDataForYear`. A caller that caught the error reads the empty list, and the class, which
  `xippios.core.data_gov` held, now stands in `xippios.usda.fas`.
  (https://github.com/xippios/sdk-usda-esr/issues/88,
  https://github.com/xippios/sdk-usda-psd/issues/53)
- `get_time_series` spans at most 24 market years over MCP, where it spanned 100, and the
  option `--series-years` of the MCP server sets the ceiling from 1 to 100, while in Python
  and over HTTP it stays 100. A longer range is refused before the first request in
  xippios-core's wording, which names the range, the ceiling and the option and says that
  nothing was sent. (sdk-core ADR-0054, https://github.com/xippios/sdk-usda-psd/issues/55)
- `list_countries` refuses a `region_code` that no packaged country carries with
  `UnknownCode`, naming the closest codes, and `R00` with its hint that the world total is
  `get_world_data`'s, where it answered the empty list. `R15` keeps its four countries.
  (https://github.com/xippios/sdk-usda-psd/issues/30)
- The endpoint wrappers under `api/` return core's `Answer`, the parsed answer as its
  `payload` beside the time it was retrieved as its `retrieved_at`, where they returned the
  parsed records themselves, so a caller of `api.get_commodities()` or another wrapper reads
  its `.payload`. (https://github.com/xippios/sdk-core/issues/479,
  https://github.com/xippios/sdk-usda-psd/issues/53)

## [0.4.0] - 2026-11-20

### Added

- `xippios.usda.psd.mcp.build()` returns the read-only tool set that `xippios-usda-psd-mcp`
  serves, xippios-core's `ToolSet` with the caps of `tasks.MCP_CAPS`, so a host serves the
  same tools beside other sources' in one server. `ENV_VARS`, beside `SOURCE`, names the
  one variable the package reads, `DATA_GOV_API_KEY`, secret and required.
  (https://github.com/xippios/sdk-core/issues/245,
  https://github.com/xippios/sdk-template/issues/81)

### Changed

- `CLAUDE.md` cites the choice of `IntEnum` for `AttributeId` and `UnitId` by the pull
  request that took it, where it gave only a date, and calls the slices by that name alone.
  `scripts/refresh_upstream.py` dates the find of the portal's Swagger document without
  naming who found it, and `docs/upstream/FETCHED.md` takes that text at its next capture.
  (https://github.com/xippios/sdk-usda-psd/issues/19)
- `xippios-usda-psd-mcp` names itself in its usage line and its errors, an unknown option
  ending `xippios-usda-psd-mcp: error: unrecognized arguments: --<option>`, where they named
  the server, `xippios-usda-psd`. Its help says that `--allow-remote` changes nothing, since
  this read server is not held to loopback. (https://github.com/xippios/sdk-core/issues/167)
- A tool's error answer sets `isError` on its result beside the text
  `error: <ErrorClass>: <message>`, an unknown commodity code's `UnknownCode` as well as a
  refused argument, so a client tells a refusal from data without reading the text.
  (https://github.com/xippios/sdk-core/issues/168)
- A refusal that names another task names its MCP tool too, so an agent calls the tool it
  is told of: the country code `00` points to `get_world_data` (over MCP, the tool
  `usda_psd_get_world_data`), as does the region `R00`, an attribute id the packaged list
  lacks to `list_commodity_attributes` (`usda_psd_list_commodity_attributes`), and a region
  no country carries to `list_regions` and `list_countries` (`usda_psd_list_regions`,
  `usda_psd_list_countries`). (https://github.com/xippios/sdk-core/issues/111)
- A route answers an argument that its schema refuses, a `market_year` of `2023/24` or a
  missing `commodity_code` say, as problem details before the task runs: HTTP 422, the
  title `InvalidRequestError` and the detail `<argument>: <message>`, where FastAPI's own
  422 listed its error details with the input. (https://github.com/xippios/sdk-core/issues/66)
- A refusal of a commodity, country, attribute or region code that the packaged lists lack
  ends with `If upstream added it since, the packaged list is out of date.`, where it
  named the maintainers' `/refresh-reference-data`, which an agent cannot run.
  (https://github.com/xippios/sdk-core/issues/111)
- Adopts sdk-template v0.3.4, from v0.3.1, with conventions 1.27 and no new core minor: the
  floor stays `xippios-core~=0.3.0`, and no module or test changes. The README lists the
  documents a change follows under `## Documents`, and `CLAUDE.md` takes the place of
  `.claude/family.md`, which the update deletes, and cites sdk-core's records as
  `sdk-core ADR-NNNN`. (https://github.com/xippios/sdk-template/releases/tag/v0.3.4,
  https://github.com/xippios/sdk-usda-psd/issues/17)
- From sdk-template v0.3.0 to v0.3.1, with no new core minor, the floor staying
  `xippios-core~=0.3.0` (conventions §15): `.github/CODEOWNERS` is rendered from the
  template's answers and names the code owner whose review a change needs on `.github/`,
  `CLAUDE.md`, `.claude/`, `pyproject.toml` and `.copier-answers.yml`;
  `.gitignore` leaves copier's `*.rej` and `*.orig` out; `.claude/family.md`,
  `/adopt-release`, `/release-prep` and the PR template no longer have the author of a
  pull request merge it.

### Breaking

- A tool refuses an argument that it does not declare before it runs, whatever its value:
  `usda_psd_get_data` called with `country` for `country_code` answers
  `error: InvalidRequestError: country: Not an argument of this tool` and names the
  arguments it takes, where the argument was dropped and the tool fetched every country.
  (https://github.com/xippios/sdk-core/issues/84)
- `NoDataForYear`, raised for a market year PSD holds no data for, is xippios-core's
  `xippios.core.data_gov.NoDataForYear`, and `xippios.usda.psd.errors` is gone. The class
  is still a `NotFoundError` with `path`, its message still names commodity, country and
  market year, and an `except NotFoundError` catches it as before.
  (https://github.com/xippios/sdk-core/issues/106)
- Adopts sdk-template v0.4.0, from v0.3.4, with `core_version=0.4.0`: the package depends
  on `xippios-core~=0.4.0`, its extras likewise, and follows conventions 1.28.
  (https://github.com/xippios/sdk-template/releases/tag/v0.4.0,
  https://github.com/xippios/sdk-usda-psd/issues/44)

## [0.3.0] - 2026-10-29

This release requires xippios-core 0.3.0 and sdk-template v0.3.0 as its floor
(`xippios-core~=0.3.0`, the extras likewise); 0.2.0 does not work on core 0.3.0: it is
bound to core 0.2.x (`~=0.2.0`), and while core is 0.x a minor keeps no compatibility
with the one before it (conventions §12, ADR-0018).

Adopted xippios-core 0.3.0, sdk-template v0.3.0 and conventions 1.22 (conventions §15).

### Changed

- BREAKING: requires xippios-core 0.3.x (`xippios-core~=0.3.0`), and the `mcp`, `http`
  and `testing` extras name `xippios-core[...]~=0.3.0` likewise, in place of `~=0.2.0`.
- BREAKING: the `list_*` tasks' `meta` is built by core's `PackagedList` (ADR-0022, rule
  1): `meta.retrieved_at` is when the packaged list was fetched (the file's `fetched`, a
  UTC time to the second since the refresh of 2026-10-28), no longer when the task
  answered, and `meta.vintage` is `None`, no longer the fetch date.
- BREAKING: `_client.policy` gives way to `_client.gateway`, core's
  `xippios.core.data_gov.Gateway`, whose `Gateway.policy` is the one quota policy per
  process for `DATA_GOV_API_KEY`. The gateway's `API_KEY_*` refusals, its 429 and its
  `NOT_FOUND` keep their error classes; a 429's message no longer says "Nothing was
  retried"; a request into a spent quota waits within the policy's `pause_cap` (30 s by
  default) or is refused with `source` `"api.data.gov"`, not `"usda-psd"`, and a message
  that starts "api.data.gov quota of the key in DATA_GOV_API_KEY spent".
- BREAKING: the nine endpoint wrappers take conventions 1.22 §2's names, module and
  function alike: the upstream operation in snake case without the `PSDData_` prefix
  every operation shares, so `PSDData_GetCommodityDataByYear` is
  `get_commodity_data_by_year` in `api/get_commodity_data_by_year.py`, and likewise
  `get_commodities`, `get_commodity_attributes`, `get_countries`,
  `get_country_commodity_data_by_year`, `get_data_release_info`, `get_regions`,
  `get_units_of_measure` and `get_world_commodity_data_by_year`. The old names are no
  longer importable from `xippios.usda.psd.api`. The fixture directories follow
  (`tests/fixtures/get_commodities/`, conventions §10); the three fixtures over the
  256 KiB cap are re-recorded, cut, under the new names (below). `meta.endpoint` and the
  packaged lists' `endpoint` keep the verbatim operation id
  (`"PSDData_GetCommodityDataByYear"`), and the tasks, MCP tools and HTTP routes are
  unchanged.
- BREAKING: `get_time_series` takes `(commodity_code, country_code, start_year,
  end_year, attribute_id=None)`: `attribute_id` moves after `end_year`, so a positional
  call of 0.2.0 (`get_time_series("0440000", "US", 28, 2021, 2023)`) no longer works;
  name it, `attribute_id=28`. It takes an id, a list of ids (`[28, 88]`) or, omitted,
  every attribute; each year's records come in upstream's order, every id is checked
  before the first request, an empty list is refused, and `meta.request` carries
  `attribute_id` as given or leaves it out. Since the parameter takes a list, the HTTP
  route is `POST /usda-psd/get_time_series` with a JSON body, no longer `GET` with query
  parameters (conventions §9). MCP calls name their arguments and are unaffected.
- `meta.request` leaves out a parameter left `None`: `get_data` without `country_code`,
  `get_release_dates` without its filters, and the `list_*` tasks without theirs.
- An unknown code or attribute id is refused with core's `UnknownCode`, an
  `InvalidRequestError` as before: its message reads "'0410001' is not a commodity_code
  in the packaged commodities list (fetched 2026-10-28). Did you mean ...", ends "If
  upstream added it since, the packaged list needs a refresh (/refresh-reference-data).",
  its `fetched` is a datetime and its `closest` a tuple.
- An MCP tool argument the schema refuses is answered
  `error: InvalidRequestError: <argument>: <message>` (core 0.3.0).
- `enums.py` is rendered by core's `render_enums` and formatted by ruff;
  `AttributeId`, `UnitId`, their members and values are unchanged.
  `scripts/refresh_reference.py` writes the packaged lists with core's
  `PackagedList.write` and `dump_upstream`, `fetched` as a UTC time to the second.
- `scripts/check-siblings.sh` is replaced by the template's
  `.github/scripts/check-siblings.sh`, which `siblings.yml` runs and which finds the
  siblings under `xippios.usda` itself.
- `docs/upstream/FETCHED.md` follows conventions §3: `Fetched` is the UTC time of the run
  with `Z`, an Attribution section says the documentation is a work of the United States
  Government (17 U.S.C. § 105) and that no page or document read states a copyright line,
  licence or terms of use, the table's last column is Note, and the excerpt rows keep the
  shared documents' size and sha256; `scripts/refresh_upstream.py` checks every page and
  document for such a statement on every run. The snapshot was refreshed on 2026-10-28:
  both Swagger documents are unchanged since 2026-10-23, byte for byte.
- From sdk-template v0.2.1 to v0.3.0: `tests/test_family.py`, core's family check,
  replaces `tests/test_layout.py`, `tests/test_adapters.py` and two structural tests of
  `tests/test_tasks.py`; `publish.yml` tags a release from its merge; `ci.yml` checks the
  CHANGELOG entry and the fixture cap; `gates.yml` arrives switched off; `CLAUDE.md`
  imports the family rules from `.claude/family.md`.
- `get_top_countries` gains `region_code` (rank one PSD region's countries, mapped
  through the packaged countries list, checked before the call against the regions
  the packaged countries carry, `R15` included; an unknown one is `UnknownCode` naming
  the closest, and `R00`, World, a hint that the world total is `get_world_data`'s) and
  `exclude_groupings` (`True` leaves out `tasks.GROUPINGS`, PSD's eight
  aggregates: `E4`, `E2`, `E3`, `C1`, `T3`, `X8`, `Z7`, `ZZ`); by default nothing is
  excluded, as before. `meta.vintage` is the latest release among the records ranked
  after both apply, and `meta.request` now carries `exclude_groupings`.
- `get_release_dates` and `get_latest_release` gain `since`, a release month
  `"YYYY-MM"` as `meta.vintage` writes it, checked before the call: `get_release_dates`
  keeps the records of releases strictly after it, `get_latest_release` answers an empty
  list when the newest release is not later, `meta.vintage` still naming that release.
- Over MCP, `get_data`, `get_release_dates` and `get_time_series` keep the 200 rows or
  64 KB, and a cut answer's note names their filters: "filter by country_code to see the
  rest", "filter by market_year, country_code or since to see the rest", "filter by
  attribute_id or narrow start_year and end_year to see the rest" (conventions §8,
  ADR-0016).
- `tests/test_slices.py` pins the key `get_balance_sheet` gives each of the 85 packaged
  attribute ids, so a reference refresh that renames an attribute or adds an id under an
  existing name fails a test and is recorded here as a breaking change (conventions §12).
- The three fixtures over the 256 KiB cap are re-recorded on 2026-10-28, cut at 200,000
  bytes and marked `truncated` (ADR-0019): `get_commodity_data_by_year/corn_all_2023.json`
  (1,360 of 1,875 records), `get_commodity_data_by_year/wheat_all_2023.json` (1,359 of
  1,845) and `get_data_release_info/wheat.json` (1,851 of 7,754, market years 1960 to
  1978, the list being ordered by market year); the tests assert what the cut answers
  hold.
- The five packaged lists are refreshed from upstream on 2026-10-28
  (`/refresh-reference-data`, five keyed calls), each file's `fetched` now the UTC time
  of its fetch to the second (`countries.json`: `2026-10-28T21:42:03Z`), which the
  `list_*` tasks give as `meta.retrieved_at` and `UnknownCode` names as "fetched
  2026-10-28", as do `enums.py`'s class docstrings. Records unchanged, none changed,
  added or gone: commodities 63, countries 251, regions 15, units of measure 42,
  commodity attributes 85; `get_balance_sheet`'s keys and the `AttributeId` and `UnitId`
  members stay as they were.

### Removed

- `xippios.usda.psd.errors.UnknownCode`, replaced by `xippios.core.UnknownCode`.
- `params.PackagedList` and `params.packaged_values`: core's
  `PackagedList.load(params.PACKAGE, name)` reads a packaged list.

## [0.2.0] - 2026-10-26

### Changed

- BREAKING: requires xippios-core 0.2.x (~=0.2.0); 0.1.0 does not work on core 0.2.0
  (`AsyncClient.get` passes `auth=` to a `request` override that did not take it, so the
  first request raised `TypeError`). The `mcp`, `http` and `testing` extras name
  `xippios-core[...]~=0.2.0` likewise (conventions §12, ADR-0018).
- Adopts xippios-core 0.2.0, sdk-template v0.2.0 and conventions 1.13 (conventions §15).
- The client's quota handling is core's `QuotaPolicy` (ADR-0015), installed on the
  gateway's `x-ratelimit-limit` and `x-ratelimit-remaining` with a one-hour `window`:
  `QuotaAwareClient` and its cache probe, `Quota`, `quota()`, `observe_quota`,
  `quota_pause` and `QUOTA_WINDOW` are removed from `_client`, and `_client.policy`
  with `policy.snapshot()` replaces `quota()`. A spent quota still waits within
  `RetryPolicy.backoff_max` or raises `RateLimitError` without sending.
- A 429 is retried only when its wait is within `RetryPolicy.backoff_max`: core asks
  `classify` before it retries (ADR-0015), so a 429 without `Retry-After` is raised after
  one request with the one-hour `retry_after`, not after four. Its message describes the
  policy's snapshot and says that nothing was retried.
- Error messages quote the gateway's text with its URL written `<host>` (conventions §5,
  ADR-0005 amendment).
- `usda_psd_list_countries` returns all 251 countries over MCP through a cap of its own,
  `tasks.MCP_CAPS` (ADR-0016), passed by `mcp.py`; every other tool keeps 200 rows or
  64 KB, with core's note "narrow the query to see the rest". The docstring of
  `list_countries` no longer tells agents to filter past the cap.
- `enums.py` re-rendered by core's `render_int_enums` (ADR-0008 amendment): members and
  values unchanged; the docstrings are ASCII-only and `__all__` lists one name per line.
  `scripts/refresh_reference.py` drops `render_id_enums` and `member_names` for
  `render_int_enums` with `id_name_pairs`, needs no formatting step after a refresh, and
  takes `--render-only` to regenerate `enums.py` from the packaged files without a request.
  It has the template's shape: `ID_LISTS` for `unitsOfMeasure` and `commodityAttributes`,
  the two id lists, and `TABLES` of its own for commodities, countries and regions; the
  packaged files are unchanged.
- Tests: `tests/conftest.py` drops `placeholder_api_key`, `PLACEHOLDER_KEY` and
  `fresh_quota`, and `test_tasks.py` drops `test_replay_tests_send_the_placeholder_key`:
  core's pytest plugin pins the key named in `xippios_placeholder_key_envs` and forgets
  every quota snapshot around each offline test (ADR-0013). The tests of the quota
  machinery core now owns go from `test_client.py`; one test, marked `rate_limited`,
  replays the recorded 429 through the policy.
- mypy checks `scripts/` too; `tests/test_layout.py` walks the namespace levels up to
  `xippios` and stops there (sdk-template v0.2.0).
- The sdist ships no tests: `tests` leaves its include list, whose patterns are anchored
  (sdk-template v0.2.0).
- `tests/test_live.py` has the template's reachability check `test_upstream_answers` again:
  a plain request to the base URL without the key, so it spends no quota call. The twelve
  keyed tests are unchanged.
- CI: `ci.yml` is the template's, core's file byte for byte, and runs pre-commit too; the
  ADR-0006 sibling proof moves to `.github/workflows/siblings.yml`.
  `.github/workflows/live.yml` runs the live tests nightly at 01:25 UTC and on demand
  (conventions §10).
- From sdk-template v0.2.0 too: `publish.yml` refuses a `pyproject.toml` with
  `[tool.uv.sources]`; `.secrets.baseline` drops the `is_swagger_file` filter, so the
  Swagger snapshots in `docs/upstream/` are scanned now; the new `/adopt-release` command
  and the re-rendered `.claude/commands`.

## [0.1.0] - 2026-10-24

### Added

- Scaffold from [sdk-template](https://github.com/xippios/sdk-template): configured
  client for USDA FAS PSD Online, MCP server and FastAPI router wired to the task
  layer, test harness, CI and publishing.
- Upstream documentation snapshot in `docs/upstream/` (2026-10-23): the PSD part of
  the FAS Open Data Services Swagger 2.0 document as the portal loads it
  (`openapi/portal-document.json`) and as the API serves it itself
  (`openapi/backend-docs-v1.json`), nine `/api/psd/` operations each, the
  ESR and GATS paths left out. `FETCHED.md` records the full documents' sizes and
  sha256 and the pages that hold no documentation text.
- `scripts/refresh_upstream.py`: regenerates the snapshot reproducibly, stdlib only and
  without a key (`uv run scripts/refresh_upstream.py`).
- Endpoint wrappers for the nine PSD operations, named after the snapshot's
  operationIds: the five reference lists (`PSDData_GetCommodities`, `PSDData_GetCountries`,
  `PSDData_GetRegions`, `PSDData_GetUnitsOfMeasure`, `PSDData_GetCommodityAttributes`),
  the data by country, for every country and for the world
  (`PSDData_GetCountryCommodityDataByYear`, `PSDData_GetCommodityDataByYear`,
  `PSDData_GetWorldCommodityDataByYear`) and the release dates
  (`PSDData_GetDataReleaseInfo`). Models mirror the recorded records: `CommodityData`
  with `value` as `Decimal` and attribute and unit ids as plain `int`, so a new upstream
  id never fails an answer, and `DataReleaseInfo`.
- Tasks `get_data(commodity_code, market_year, country_code=None)` (one country, or every
  country through the `country/all` path), `get_world_data(commodity_code, market_year)`
  and `get_release_dates(commodity_code, market_year=None, country_code=None)`, as MCP
  tools `usda_psd_get_data`, `usda_psd_get_world_data`, `usda_psd_get_release_dates`
  and HTTP routes. Codes and the market year are checked before any call. The data
  tasks set `meta.vintage` to the PSD release that last revised the result, the latest
  `calendarYear`-`month` of its records (`"2026-07"`), and leave `meta.published_at`
  empty: PSD gives a month, no day. A market year without data is `NoDataForYear`,
  a `NotFoundError`, naming commodity, country and year. `get_release_dates` filters
  upstream's full list by market year and country, for polling over MCP.
- Tasks `list_commodities(search=None)`, `list_countries(region_code=None, search=None)`,
  `list_regions()`, `list_units_of_measure()` and `list_commodity_attributes(search=None)`,
  as MCP tools `usda_psd_list_*` and HTTP routes. They answer from the packaged lists
  without an upstream call, records in upstream order and unchanged; `meta.endpoint` is
  the operation the list was fetched from, `meta.vintage` the day it was fetched
  (`"2026-10-23"`), `meta.retrieved_at` when the task answered, `meta.request` the
  filters. `search` keeps records whose code or name (for countries also the GENC code)
  contains the text, ignoring case;
  `region_code` keeps the countries of one region, exactly (`"R15"`, which
  `PSDData_GetRegions` lacks, included; an unknown region is an empty list), so agents
  can see past the MCP cap of 200 rows (251 countries). Live tests check each packaged
  list against the live one.
- Slices, as MCP tools `usda_psd_get_*` and HTTP routes, composing the existing
  wrappers and packaged lists, records unchanged (ADR-0003):
  `get_balance_sheet(commodity_code, country_code, market_year)` pivots one country-year
  into one `BalanceSheet` record, lossless, its `attributes` keyed by the packaged
  attribute name (with the id for an id whose name the list gives to several ids, so a key
  is the same in every answer of a package version; `"attribute <id>"` for an id the list
  lacks), each `BalanceSheetEntry` with its own `unit_id`; an empty answer is
  `NotFoundError`. `get_time_series(commodity_code, country_code, attribute_id,
  start_year, end_year)` makes one request per market year from 1960 on, at most 100
  market years per call, oldest first, and leaves a year without data (`NoDataForYear`)
  or without the attribute out, no gap filled; any other error is raised.
  `get_top_countries(commodity_code, market_year, attribute_id, n=10)` ranks the
  `country/all` records of one attribute by value, ties in upstream order, groupings
  such as `E4` included; `meta.vintage` is the latest release among every record ranked.
  `get_latest_release(commodity_code)` keeps the records of the newest release, with
  that release as `meta.vintage`; over MCP at most 200 rows, `get_release_dates` serves
  any part of the list in full.
- `errors.NoDataForYear`, a `NotFoundError`: `classify` raises it for PSD's empty
  `text/plain` 404 on a data path, the answer for a market year without data, and the
  data tasks raise it again naming commodity, country and year; the gateway's
  `NOT_FOUND` stays a plain `NotFoundError` and reaches the caller unchanged.
- `params.validate_attribute_id` and `params.attribute_names`: attribute ids are checked
  against the packaged `commodityAttributes` list before any call; `UnknownCode` names
  the closest ids and takes an integer value and its own reason.
- Client (ADR-0010): `classify` maps api.data.gov's `API_KEY_*` answers to `AuthError`
  naming the code and `DATA_GOV_API_KEY`, a 429 to `RateLimitError` (`Retry-After`, else
  one hour), the gateway's `NOT_FOUND` to `NotFoundError` and PSD's empty-body 404 to
  `NoDataForYear`, a `NotFoundError`. The
  client keeps 60 requests per minute, one at a time, asks for JSON, and records the
  gateway's `x-ratelimit-*` headers in `quota()`, never from a cache hit. Once the
  hourly quota is spent it waits before the next request when the wait is within
  `RetryPolicy.backoff_max`, and otherwise raises `RateLimitError` with `retry_after`
  without sending; a request the cache can answer is never delayed or refused.
- Packaged reference data: the five lists under `reference/` with provenance, written by
  `scripts/refresh_reference.py` through `api/`; `enums.AttributeId` and `enums.UnitId`
  (`IntEnum`, named after upstream's names); `params.validate_commodity_code`,
  `validate_country_code` (raising `errors.UnknownCode` with the closest packaged codes,
  or a hint for `"all"` and `"00"`) and `validate_market_year`.
- Recorded fixtures: the five lists; wheat US, wheat and corn for every country, wheat
  and soybeans world, all 2023; wheat US 2021 and 2022 for the time series; the wheat
  release dates; an unknown commodity, country and market year; valid codes without
  data (wheat, Bermuda, 2023: 200 `[]`); market year 1900 for every country and the
  world (404, empty body); an invalid key; and the gateway's 429 (`OVER_RATE_LIMIT`,
  `Retry-After: 3151`, `x-ratelimit-remaining: 0`), recorded after spending the hourly
  quota. `CLAUDE.md` records what each answered.
- `scripts/check-siblings.sh` and the CI job `siblings`: this wheel and
  `xippios-usda-nass` install side by side, import, pass `uv pip check`, and add no
  `__init__.py` to `xippios/` or `xippios/usda/` (ADR-0006).

### Removed

- The template's live reachability test `test_upstream_answers`: it sent the key to `/`,
  which the gateway answers 404, spending a quota call. Each task has its own live smoke
  test instead, twelve in all.
