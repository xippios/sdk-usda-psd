# What PSD does but never documents

Notes, written by hand, on what USDA FAS PSD Online's API does that no page of this snapshot
states (sdk-core's conventions §3, sdk-core ADR-0028). The two Swagger documents under
`openapi/` are the reference for names and parameters: they type `commodityCode` and
`countryCode` as strings and `marketYear` as `int32`, describe every operation's answer as
`type: object` and define no schema beside it. The answers' shapes, PSD's empty answers and
the gateway's refusals below come from the wire, and `models.py`, `_client.classify` and
`tests/fixtures/` follow it. `scripts/refresh_upstream.py` neither writes nor checks this
file, and `FETCHED.md` lists it in a row of its own.

Each note ends with its probe: the date, the operation by the `operationId` the snapshot
gives it, and the sample, a fixture named by its path under `tests/fixtures/`, whose
`recorded_at` gives the time of the request. The answers recorded whole on 2026-10-23 that
the fixtures of 2026-10-28 keep cut are in commit `07b88ad` of `main`, and a note read
across them ends with `Observed:` and that commit in place of a fixture. The notes moved
here on 2026-11-26 from `CLAUDE.md`, and no request was sent to move them. The probes of
2026-12-04 are one run of `scripts/record_releases.py`, whose answers are the fixtures named,
and one of `scripts/probe_facts.py`, whose answers are not recorded: a note on one of those
names its URL, its time and what came back.

## The answers' shapes

### The five lists

Unit descriptions are padded with spaces to 20 characters (`"(1000 MT)           "`);
attribute names are not unique (`Total Disappearance` is 126 and 173, `Fresh Dom.
Consumption` 133 and 135); four countries sit in region `R15`, which `PSDData_GetRegions`
does not list. The record shapes are in `models.py`, each naming its fixture.

Probe: 2026-10-23, `PSDData_GetCommodities`, `PSDData_GetCountries`, `PSDData_GetRegions`,
`PSDData_GetUnitsOfMeasure` and `PSDData_GetCommodityAttributes`; samples
`tests/fixtures/get_commodities/all.json`, `tests/fixtures/get_countries/all.json`,
`tests/fixtures/get_regions/all.json`, `tests/fixtures/get_units_of_measure/all.json` and
`tests/fixtures/get_commodity_attributes/all.json`.

### Country names stop at 30 characters

The countries list stops every `countryName` at 30 characters: none of its 251 names is
longer, and of the four that long, three are cut short, `"Union of Soviet Socialist Repu"`
(`UR`), `"Falkland Islands (Islas Malvin"` (`FA`) and `"Trust Territory of the Pacific"`
(`NQ`), while `"St. Vincent and the Grenadines"` (`VC`) is whole. The names of the other
lists stay below it: a commodity's reaches 28 characters, a region's 24 and an attribute's 22,
and a unit's description is padded to 20. The package keeps every name as PSD sends it, so
`list_countries` and `meta.names` give the cut ones.

Probe: 2026-10-23, `PSDData_GetCountries`; sample `tests/fixtures/get_countries/all.json`,
whose 251 records the packaged list `src/xippios/usda/psd/reference/countries.json`, fetched
again on 2026-10-28, holds unchanged. The other lists' lengths are read from their packaged
files under `src/xippios/usda/psd/reference/`. The note was written on 2026-12-04 from these
files, and no request was sent for it.

### The data records

The three data operations answer the same record, one per country and attribute (wheat in
the United States, 2023: 15): `commodityCode`, `countryCode` (`"00"` in world records),
`marketYear`, `calendarYear` and `month` as digit strings (`"2023"`, `"2026"`, `"07"`),
`attributeId` and `unitId` as integers and `value` as a JSON number with four fractional
digits (`222218.0000`). Every recorded id is in the packaged lists.

Probe: 2026-10-23, `PSDData_GetCountryCommodityDataByYear` and
`PSDData_GetWorldCommodityDataByYear`; samples
`tests/fixtures/get_country_commodity_data_by_year/wheat_us_2023.json` and
`tests/fixtures/get_world_commodity_data_by_year/wheat_world_2023.json`, recorded again on
2026-12-04 in the same shape.

### Every country at once

`country/all` is the largest answer and has no paging: corn 2023 was 1,875 records and
275,759 bytes of JSON on 2026-10-28, wheat 2023 1,845 records and 271,471 bytes on
2026-12-04, both ordered by country code, and on 2026-10-23 the whole answers held 125 and
123 countries. The fixtures are cut at 200,000 bytes and keep the countries from AF to RH
(corn) and to RS (wheat), the whole sizes in their `original_count` and `original_bytes`.

Probe: 2026-10-28 and 2026-12-04, `PSDData_GetCommodityDataByYear`; samples
`tests/fixtures/get_commodity_data_by_year/corn_all_2023.json` (2026-10-28) and
`tests/fixtures/get_commodity_data_by_year/wheat_all_2023.json` (2026-12-04), recorded cut.

### The release list

One record per country and market year, `commodityCode`, `countryCode`, `marketYear`,
`releaseYear` and `releaseMonth`, all digit strings: a month, no day, no time, no zone.
Wheat's list was 7,754 records and 837,433 bytes on 2026-10-28 and again on 2026-12-04,
ordered by market year, oldest first, within a year by country code, and in another order
on 2026-10-23. Since 2026-12-04 the fixture keeps the end of the list, 1,851 records of 125
countries in part of market year 2012 and all of 2013 to 2026, whose newest release is
2026-11, where the cut of 2026-10-28 kept market years 1960 to 1978. The whole list of
2026-10-23 held 145 countries, market years 1960 to 2026 and no world record.

Probe: 2026-12-04, `PSDData_GetDataReleaseInfo`; sample
`tests/fixtures/get_data_release_info/wheat.json`, recorded cut, its last 200,000 bytes.

### A data record names the release that last revised it

A data record's `calendarYear` and `month` are the release that last revised it: for wheat
2023 every one of the 123 countries matched its record of the release list exactly, and the
world records carried the latest of them, 2026-10. In every case recorded with its whole
release list (wheat 2023: the United States, every country and the world) the latest
`calendarYear`-`month` of an answer equals the release list's record for the same commodity,
market year and country, or the latest across countries, and the corn and soybeans
recordings are consistent in themselves.

Observed: 2026-10-23, `PSDData_GetCountryCommodityDataByYear`,
`PSDData_GetCommodityDataByYear`, `PSDData_GetWorldCommodityDataByYear` and
`PSDData_GetDataReleaseInfo`, in the whole answers of commit `07b88ad`.

Recorded again in one run within 5 seconds, wheat 2023 holds it: the United States answers
2026-07, its record of the list; each country of the cut answer for every country answers
its own record, Colombia (`CO`) and Paraguay (`PA`) 2026-11; and the world answers 2026-11,
the newest release the list names for 2023. The replay tests of `tests/test_tasks.py` hold it on these
recordings.

Probe: 2026-12-04, `PSDData_GetDataReleaseInfo`, then
`PSDData_GetCountryCommodityDataByYear`, `PSDData_GetCommodityDataByYear` and
`PSDData_GetWorldCommodityDataByYear` for wheat 2023; samples
`tests/fixtures/get_data_release_info/wheat.json`,
`tests/fixtures/get_country_commodity_data_by_year/wheat_us_2023.json`,
`tests/fixtures/get_commodity_data_by_year/wheat_all_2023.json` and
`tests/fixtures/get_world_commodity_data_by_year/wheat_world_2023.json`.

### No page read states PSD's release day or time

The release list and the data records give a release's year and month alone, and no page
read on 2026-12-04 states the day or the time of a PSD release. USDA's page of the WASDE
report states "2026 WASDE Release Dates (12:00pm ET)", Jan. 12, Feb. 10, Mar. 10, Apr. 9,
May 12, Jun. 11, Jul. 10, Aug. 12, Sep. 11, Oct. 9, Nov. 10 and Dec. 10, and "December 2026
WASDE Report (Release time: 12:00 PM ET, December 10)", but names neither PSD nor FAS. PSD
Online's bulk file answered with `Last-Modified: Tue, 17 Nov 2026 20:02:11 GMT`, while the
release list's newest release was 2026-11. So `meta.published_at` stays empty: a day taken
from the WASDE calendar or from the bulk file would be an assumption, not PSD's.

Probe: 2026-12-04, sent once each without a key by `scripts/probe_facts.py`, not recorded.
`GET https://www.usda.gov/about-usda/general-information/staff-offices/office-chief-economist/commodity-markets/wasde-report`
at 19:55:32Z: HTTP 200, `text/html`, 159,490 bytes, sha256
`c55e9036928af6b6f64e68a658199b941b67949417f98dee4d379abf7a53de34`,
`Last-Modified: Fri, 04 Dec 2026 03:05:56 GMT`.
`HEAD https://apps.fas.usda.gov/psdonline/downloads/psd_alldata_csv.zip` at 19:55:30Z:
HTTP 200, `application/x-zip-compressed`, ETag `"fc876a88ce76dd1:0"`, no `Content-Length`.

## Empty answers and refusals

### Unknown codes and codes without data answer the empty list

An unknown commodity code (`commodity/9999999/country/US/year/2023`) and an unknown country
code (`commodity/0410000/country/XX/year/2023`) answer HTTP 200 with `[]`, and so do valid
codes without data: wheat for Bermuda in 2023 (`commodity/0410000/country/BD/year/2023`;
PSD's `BM` is Burma, which has wheat data).

Probe: 2026-10-23, `PSDData_GetCountryCommodityDataByYear`; samples
`tests/fixtures/get_country_commodity_data_by_year/unknown_commodity.json`,
`tests/fixtures/get_country_commodity_data_by_year/unknown_country.json` and
`tests/fixtures/get_country_commodity_data_by_year/no_data_valid_codes.json`.

### A market year without data answers an empty 404

Market year 1900 answers HTTP 404 with an empty `text/plain` body on every data form: one
country, every country and the world. A market year PSD has not released answers otherwise,
as the next note shows.

Probe: 2026-10-23, `PSDData_GetCountryCommodityDataByYear`,
`PSDData_GetCommodityDataByYear` and `PSDData_GetWorldCommodityDataByYear`; samples
`tests/fixtures/get_country_commodity_data_by_year/unknown_year.json`,
`tests/fixtures/get_commodity_data_by_year/year_1900.json` and
`tests/fixtures/get_world_commodity_data_by_year/year_1900.json`.

### A market year not released answers the empty list

Market year 2027, the year after the newest of wheat's release list, answered HTTP 200 with
`[]` as `application/json` on every data form: one country, every country and the world. It
is the answer of codes without data, not the empty 404 of 1900, so the data tasks answer it
with the empty list and no note. The time series cannot tell it from a year without data, so
it reads the release list first and refuses a range that ends past the list's newest market
year with `NotFoundError` naming that year, as sdk-core's conventions §4 asks.

Probe: 2026-12-04, `PSDData_GetCountryCommodityDataByYear`,
`PSDData_GetCommodityDataByYear` and `PSDData_GetWorldCommodityDataByYear`, after
`PSDData_GetDataReleaseInfo` named 2026 its newest market year; samples
`tests/fixtures/get_country_commodity_data_by_year/wheat_us_2027.json`,
`tests/fixtures/get_commodity_data_by_year/wheat_all_2027.json` and
`tests/fixtures/get_world_commodity_data_by_year/wheat_world_2027.json`.

### The gateway refuses an invalid key

An invalid key answers HTTP 403 `{"error": {"code": "API_KEY_INVALID", "message": "An invalid
api_key was supplied. Get one at https://api.fas.usda.gov:443"}}`, with no quota headers.

Probe: 2026-10-23, `PSDData_GetCommodities`; sample
`tests/fixtures/get_commodities/invalid_key.json`.

### The gateway's hourly quota

Every keyed answer carries `x-ratelimit-limit: 1000` and `x-ratelimit-remaining`, and `via`
names api.data.gov's API Umbrella. The quota was spent on purpose on 2026-10-23, 987 calls
at the client's pace, and a fresh process then recorded HTTP 429 `{"error": {"code":
"OVER_RATE_LIMIT", "message": "You have exceeded your rate limit. Try again later or contact
us for assistance: https://api.fas.usda.gov:443"}}` with `Retry-After: 3151`,
`x-ratelimit-limit: 1000` and `x-ratelimit-remaining: 0`. api.data.gov's developer manual
says "The block will automatically be lifted by waiting an hour", the wait for the 200 that
left `remaining` at 0, which carries no `Retry-After`.

Probe: 2026-10-23, `PSDData_GetCommodities`; sample
`tests/fixtures/get_commodities/over_rate_limit.json`.

### The backend document's host refuses a request without a key

The backend document names the host `apps.fas.usda.gov` under the base path `/OpenData` and
a key in the header `API_KEY`. Its `PSDData_GetRegions`, sent there without a key, answered
HTTP 403 as `application/json` with the 13-byte body `"Bad API Key"`, and with neither
`x-ratelimit-*` headers nor a `via` header: the answer is not api.data.gov's. The package
sends every request to `https://api.fas.usda.gov`, the portal document's host, and reads
none from this one.

Probe: 2026-12-04T19:55:28Z, `PSDData_GetRegions` of `openapi/backend-docs-v1.json` at
`GET https://apps.fas.usda.gov/OpenData/api/psd/regions`, sent once without a key by
`scripts/probe_facts.py`, not recorded; the body's sha256
`f67df9bd405e5ee7ef072723bc2c2498c8f71dcadb4f6d42355ae07731c872e8`.
