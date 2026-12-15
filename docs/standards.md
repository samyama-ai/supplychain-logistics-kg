# Standards

The external standards this graph uses, where each appears, and how far the
graph actually follows it.

The rules for writing code in this repo are in
[`coding-standards.md`](coding-standards.md).

**"Follows" here means the values are in the standard's format and come from a
source that publishes them. Nothing in this repo validates a value against the
standard itself.** No conformance to any standard is claimed or certified.

## Codes and identifiers

| Standard | Used for | Where | Notes |
|---|---|---|---|
| **ISO 3166-1 alpha-3** | Countries | `Country.iso3`, and `iso3` on Port, Airport, Company, Facility, Carrier | The join key across every source |
| **ISO 3166-1 alpha-2** | Countries | `Country.iso2` | Used to join airports and UN/LOCODE, which carry alpha-2 |
| **UN M49** | Regions | `Country.region`, `Country.sub_region` | As published in the country-codes dataset |
| **UN/LOCODE** | Ports | `Port.locode` | Edition 2024-2. Only 506 of 978 ports have one. Five characters, no space: `NLRTM`. |
| **IATA airport code** | Airports | `Airport.iata` | Three letters. Every airport has one. |
| **ICAO airport code** | Airports | `Airport.icao` | Four letters. Every airport in the graph has one. |
| **Harmonized System (HS)** | Goods | `ProductCategory.hs_chapter`, `Industry.hs_section`, `Product.hs_chapter` | HS 2022. Sections and two-digit chapters only. |
| **Wikidata item id** | Chokepoints | `Chokepoint.wikidata_id` | `Q899` is the Suez Canal |
| **World Bank indicator codes** | Country scores | Mapped to property names in `etl/download_data.py` | See the table below |

### What is not used

| Standard | Why not |
|---|---|
| HS headings and subheadings (4 and 6 digits) | The graph stops at the chapter. The source file has all 6,940 codes. |
| GS1 identifiers (GTIN, GLN, SSCC) | Products, sites and shipments are generated. Giving them GS1 numbers would imply real registrations. |
| IMO vessel numbers, container numbers (ISO 6346) | Vessels and containers are not modelled |
| BIC, SCAC carrier codes | Carriers are generated |

## World Bank indicators

| Indicator code | Property | Scale |
|---|---|---|
| `LP.LPI.OVRL.XQ` | `lpi_overall` | 1 low to 5 high |
| `LP.LPI.CUST.XQ` | `lpi_customs` | 1 to 5 |
| `LP.LPI.INFR.XQ` | `lpi_infrastructure` | 1 to 5 |
| `LP.LPI.ITRN.XQ` | `lpi_intl_shipments` | 1 to 5 |
| `LP.LPI.LOGS.XQ` | `lpi_logistics_quality` | 1 to 5 |
| `LP.LPI.TRAC.XQ` | `lpi_tracking` | 1 to 5 |
| `LP.LPI.TIME.XQ` | `lpi_timeliness` | 1 to 5 |
| `IS.SHP.GCNW.XQ` | `liner_connectivity` | Index; the highest value in 2004 is 100 |
| `IS.SHP.GOOD.TU` | `container_teu` | TEU a year |

Each property has a companion `<property>_year`.

## Dates, units and measures

| Quantity | Standard or unit | Format | Properties |
|---|---|---|---|
| Date | ISO 8601 | `YYYY-MM-DD`, stored as text | `order_date`, `depart_date`, `planned_arrival`, `arrival_date`, `from_date`, `to_date` |
| Month | ISO 8601 | `YYYY-MM`, stored as text | `TransitMonth.period` |
| Position | WGS 84 | Decimal degrees; south and west are negative | `lat`, `lon` |
| Distance | Kilometre | Number | any property ending `_km` |
| Weight | Kilogram | Number | any property ending `_kg` |
| Container volume | TEU, the twenty-foot equivalent unit | Whole number | `teu`, `container_teu` |
| Money | US dollar | Number, not text | any property ending `_usd` |
| Duration | Day | Number | any property ending `_days` |
| Elevation | Foot | Whole number | `Airport.elevation_ft`, as the source gives it |

Dates are text because they sort and compare correctly as text in this format,
on any engine version.

All money is in US dollars. There is no currency conversion and no other
currency in the graph.

## Trade terms

| Standard | Where | Notes |
|---|---|---|
| **Incoterms** | `PurchaseOrder.incoterm` | Five three-letter codes: `EXW`, `FCA`, `FOB`, `CIF`, `DAP`. Assigned at random. They do not affect who pays for what in the generated data. |

## Query language and interfaces

| Standard | Used for |
|---|---|
| **openCypher** | The schema file, the loader's statements and every query in the catalog |
| **Model Context Protocol (MCP)** | `mcp_server/server.py` exposes the catalog as tools |
| **GeoJSON** | The format of the Natural Earth ports file, as downloaded |
| **Hugging Face dataset card** | The header block of `DATASET_CARD.md` |

## Licences

Named here by their SPDX identifier.

| SPDX identifier | Applies to |
|---|---|
| `Apache-2.0` | The code in this repository |
| `CC-BY-4.0` | World Bank data |
| `CC0-1.0` | Wikidata |
| `PDDL-1.0` | Country codes, UN/LOCODE, HS codes |
| none | Natural Earth and OurAirports, which state "public domain" without naming a licence |

`etl/download_data.ALLOWED_LICENCES` is the full list a source may carry.

## Provenance

Not an external standard, but the one rule the whole graph rests on.

| Property | On | Values |
|---|---|---|
| `provenance` | every node and edge | `real`, `synthetic` |
| `source` | every node | the dataset's URL, or `generated` |

The W3C PROV vocabulary is not used. These two properties are this repo's own.
