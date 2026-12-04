"""Pydantic models mirroring upstream's payloads, one ``UpstreamModel`` per object.

Conventions §3 and ``/add-endpoint`` give the rules.

The snapshot types every PSD response as ``object`` and defines no schemas
(``definitions`` is empty in ``docs/upstream/openapi/portal-document.json``). The record
shapes below therefore come from the recorded answers, each named in its model's
docstring; every field is an assumption from that fixture, recorded 2026-10-23. No PSD
record carries a personal identifier. PSD's attribute and unit ids stay plain ``int``
here, not ``IntEnum``: an id PSD adds before the packaged lists are refreshed must not
fail an answer; ``enums.AttributeId`` and ``enums.UnitId`` name the packaged ids and
compare equal to them. A record's commodity, country, attribute, unit and region codes declare
the packaged list that names them, ``NamedBy`` (sdk-core ADR-0067, decision 6), so every answer
that holds the record names each code of its rows in ``meta.names``, and a code the list lacks
is said in ``meta.notes`` rather than refused: the world's ``"00"`` and the region ``"R15"``
(https://github.com/xippios/sdk-usda-psd/issues/21). A list's own code, whose name stands on
its record beside it, takes no mark.
"""

from decimal import Decimal
from typing import Annotated

from pydantic import Field
from xippios.core import NamedBy, UpstreamModel

from xippios.usda.psd.params import ATTRIBUTES, COMMODITIES, COUNTRIES, REGIONS, UNITS

__all__ = [
    "Commodity",
    "CommodityAttribute",
    "CommodityData",
    "Country",
    "DataReleaseInfo",
    "Region",
    "UnitOfMeasure",
]


class Commodity(UpstreamModel):
    """One record of ``PSDData_GetCommodities`` (``GET /api/psd/commodities``).

    Shape from ``tests/fixtures/get_commodities/all.json`` (63 records).

    Attributes:
        commodity_code: ``commodityCode``, seven digits as text, e.g. ``"0410000"``.
        commodity_name: ``commodityName``, e.g. ``"Wheat"``.
    """

    commodity_code: str = Field(validation_alias="commodityCode")
    commodity_name: str = Field(validation_alias="commodityName")


class Country(UpstreamModel):
    """One record of ``PSDData_GetCountries`` (``GET /api/psd/countries``).

    Shape from ``tests/fixtures/get_countries/all.json`` (251 records, 38 of them
    without a GENC code).

    Attributes:
        country_code: ``countryCode``, two characters, e.g. ``"US"``, ``"E4"``.
        country_name: ``countryName``, e.g. ``"United States"``.
        region_code: ``regionCode``, a code of ``PSDData_GetRegions``, e.g. ``"R01"``;
            ``"R15"`` for four countries, a region that list lacks, which a note says.
        genc_code: ``gencCode``, three letters, e.g. ``"USA"``; ``None`` where upstream
            sends ``null`` (aggregates such as ``"Africa, NEC"``).
    """

    country_code: str = Field(validation_alias="countryCode")
    country_name: str = Field(validation_alias="countryName")
    region_code: Annotated[str, NamedBy(REGIONS)] = Field(validation_alias="regionCode")
    genc_code: str | None = Field(validation_alias="gencCode")


class Region(UpstreamModel):
    """One record of ``PSDData_GetRegions`` (``GET /api/psd/regions``).

    Shape from ``tests/fixtures/get_regions/all.json`` (15 records).

    Attributes:
        region_code: ``regionCode``, e.g. ``"R00"``.
        region_name: ``regionName``, e.g. ``"World"``.
    """

    region_code: str = Field(validation_alias="regionCode")
    region_name: str = Field(validation_alias="regionName")


class UnitOfMeasure(UpstreamModel):
    """One record of ``PSDData_GetUnitsOfMeasure`` (``GET /api/psd/unitsOfMeasure``).

    Shape from ``tests/fixtures/get_units_of_measure/all.json`` (42 records).

    Attributes:
        unit_id: ``unitId``, an integer, e.g. ``8``.
        unit_description: ``unitDescription`` verbatim, e.g. ``"(1000 MT)           "``:
            upstream pads every description with spaces to 20 characters, and the
            padding is kept.
    """

    unit_id: int = Field(validation_alias="unitId")
    unit_description: str = Field(validation_alias="unitDescription")


class CommodityAttribute(UpstreamModel):
    """One record of ``PSDData_GetCommodityAttributes`` (``GET /api/psd/commodityAttributes``).

    Shape from ``tests/fixtures/get_commodity_attributes/all.json`` (85 records).
    Names are not unique: ``"Total Disappearance"`` (126, 173) and ``"Fresh Dom.
    Consumption"`` (133, 135) appear twice each.

    Attributes:
        attribute_id: ``attributeId``, an integer, e.g. ``28``.
        attribute_name: ``attributeName``, e.g. ``"Production"``.
    """

    attribute_id: int = Field(validation_alias="attributeId")
    attribute_name: str = Field(validation_alias="attributeName")


class CommodityData(UpstreamModel):
    """One forecast record of PSD's three data operations.

    ``PSDData_GetCountryCommodityDataByYear``, ``PSDData_GetCommodityDataByYear`` (the
    ``country/all`` form) and ``PSDData_GetWorldCommodityDataByYear`` answer the same
    record: one per country (``"00"`` for the world), commodity, market year and
    attribute. Shape from the fixtures ``wheat_us_2023`` (15 records), ``corn_all_2023``
    and ``wheat_all_2023`` (upstream's 1,875 and 1,845, recorded cut), ``soybeans_world_2023``
    and ``wheat_world_2023`` (13 and 15). Upstream sends the years and the month as digit
    strings (``"2023"``, ``"07"``), parsed to ``int`` here as Quick Stats' ``year`` is;
    ``value`` arrives as a JSON number and becomes ``Decimal`` (sdk-core ADR-0031, decision 1).
    Nothing is renamed, converted or re-based: a PSD market year stays a PSD market year, PSD
    country codes are not ISO codes, and ``unit_id`` names the unit of ``value``.

    ``calendar_year`` and ``month`` are the PSD release that last revised the record:
    each country's records carry the ``releaseYear``/``releaseMonth`` that
    ``PSDData_GetDataReleaseInfo`` lists for it (US: 2026, 7, in ``wheat_us_2023``), and
    the world records the latest of them (2026, 11, in ``wheat_world_2023``); its probe is
    noted in ``docs/upstream/OBSERVED.md``.
    A data task's ``meta.vintage`` is the latest of them across its records, formatted
    ``"YYYY-MM"`` with the month zero-padded (``"2026-07"``).

    Attributes:
        commodity_code: ``commodityCode``, e.g. ``"0410000"`` (Wheat).
        country_code: ``countryCode``, PSD's code, e.g. ``"US"``; ``"00"`` in world records,
            a code the packaged countries list lacks, which a note says.
        market_year: ``marketYear``, PSD's market year, e.g. ``2023``.
        calendar_year: ``calendarYear``, year of the release that last revised the
            record, e.g. ``2026``.
        month: ``month``, month of that release, 1 to 12 (upstream ``"07"`` is ``7``).
        attribute_id: ``attributeId``, an integer, e.g. ``28`` (Production). Plain
            ``int`` on purpose: an id PSD adds before the packaged lists are refreshed
            must not fail the whole answer. ``enums.AttributeId`` names the packaged ids
            and compares equal to them (``AttributeId.PRODUCTION == 28``).
        unit_id: ``unitId``, an integer, e.g. ``8`` (1000 MT); plain ``int`` for the same
            reason, named by ``enums.UnitId``.
        value: ``value``, e.g. ``Decimal("49095.0")``, in the unit ``unit_id`` names.
    """

    commodity_code: Annotated[str, NamedBy(COMMODITIES)] = Field(validation_alias="commodityCode")
    country_code: Annotated[str, NamedBy(COUNTRIES)] = Field(validation_alias="countryCode")
    market_year: int = Field(validation_alias="marketYear")
    calendar_year: int = Field(validation_alias="calendarYear")
    month: int = Field(validation_alias="month")
    attribute_id: Annotated[int, NamedBy(ATTRIBUTES)] = Field(validation_alias="attributeId")
    unit_id: Annotated[int, NamedBy(UNITS)] = Field(validation_alias="unitId")
    value: Decimal = Field(validation_alias="value")


class DataReleaseInfo(UpstreamModel):
    """One record of ``PSDData_GetDataReleaseInfo`` (``commodity/{code}/dataReleaseDates``).

    Shape from ``tests/fixtures/get_data_release_info/wheat.json``, recorded cut
    (sdk-core ADR-0040, decision 5): upstream's 7,754 records (``original_count``), one per
    country and market year, ordered by market year, of which the cut keeps the newest, part
    of 2012 and 2013 to 2026 (recorded 2026-12-04). A
    whole answer held 145 countries and market years 1960 to 2026 and no world (``"00"``)
    record (its probe is noted in ``docs/upstream/OBSERVED.md``). The release is a year and a
    month as digit strings, no day, no time, no time zone; both are parsed to ``int`` and
    nothing is combined into a date here.

    The data records carry the same release in ``calendarYear``/``month``: the data's latest
    release equals this list's record for the same commodity, market year and country, or
    the latest across countries, as the note "A data record names the release that last
    revised it" of ``docs/upstream/OBSERVED.md`` shows. So the data tasks take
    ``meta.vintage`` from the data and need no second call.
    ``get_release_dates`` serves this list for polling.

    Attributes:
        commodity_code: ``commodityCode``, e.g. ``"0410000"``.
        country_code: ``countryCode``, PSD's code, e.g. ``"US"``.
        market_year: ``marketYear``, e.g. ``2023``.
        release_year: ``releaseYear``, e.g. ``2026``.
        release_month: ``releaseMonth``, 1 to 12 (upstream ``"07"`` is ``7``).
    """

    commodity_code: Annotated[str, NamedBy(COMMODITIES)] = Field(validation_alias="commodityCode")
    country_code: Annotated[str, NamedBy(COUNTRIES)] = Field(validation_alias="countryCode")
    market_year: int = Field(validation_alias="marketYear")
    release_year: int = Field(validation_alias="releaseYear")
    release_month: int = Field(validation_alias="releaseMonth")
