"""A tiny, MADE-UP copy of data/raw/, written in the same file formats.

The tests need the shape of the public sources, not their contents, and must
run from a clean checkout with no download. So the ports here are invented
("Testport CHN-1") and placed at round coordinates in the right sea. Country
codes, HS chapter numbers and chokepoint names are the real ones, because the
code under test looks those up by name.

Several rows are planted to be wrong in a known way -- a port listed twice, a
port in the middle of the ocean, an airport in a country the list lacks -- so
the tests can check that each is dropped and counted.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from etl.download_data import SOURCES, WB_INDICATORS
from etl.generate import FAMILIES

# iso3, iso2, name, UN region, landlocked developing
COUNTRIES = [
    ("CHN", "CN", "China", "Asia", ""), ("JPN", "JP", "Japan", "Asia", ""),
    ("SGP", "SG", "Singapore", "Asia", ""), ("IND", "IN", "India", "Asia", ""),
    ("ARE", "AE", "United Arab Emirates", "Asia", ""),
    ("SAU", "SA", "Saudi Arabia", "Asia", ""), ("EGY", "EG", "Egypt", "Africa", ""),
    ("NLD", "NL", "Netherlands", "Europe", ""), ("DEU", "DE", "Germany", "Europe", ""),
    ("POL", "PL", "Poland", "Europe", ""), ("UKR", "UA", "Ukraine", "Europe", ""),
    ("USA", "US", "United States", "Americas", ""), ("BRA", "BR", "Brazil", "Americas", ""),
    ("CHL", "CL", "Chile", "Americas", ""), ("ZAF", "ZA", "South Africa", "Africa", ""),
    ("AUS", "AU", "Australia", "Oceania", ""),
    ("CHE", "CH", "Switzerland", "Europe", ""),          # no port of its own
    ("BOL", "BO", "Bolivia", "Americas", "x"),           # landlocked, developing
]
# Where each country's one airport is. Only the two landlocked ones matter:
# their gateway ports are the ones nearest their airports.
AIRPORT_AT = {"CHE": (47.0, 8.0), "BOL": (-17.0, -65.0)}

# iso3, lat, lon -- one row per invented port
PORTS = [
    ("CHN", 31.0, 122.0), ("CHN", 22.5, 114.0), ("JPN", 35.0, 139.5),
    ("SGP", 1.3, 103.8), ("IND", 19.0, 73.0), ("IND", 13.0, 80.3),
    ("ARE", 25.0, 55.0), ("SAU", 21.5, 39.2), ("EGY", 31.2, 32.3),
    ("NLD", 51.9, 4.1), ("DEU", 53.5, 9.9), ("POL", 54.4, 18.7),
    ("UKR", 46.5, 30.7), ("USA", 33.7, -118.2), ("USA", 40.7, -74.0),
    ("BRA", -23.9, -46.3), ("CHL", -33.0, -71.6), ("ZAF", -29.9, 31.0),
    ("AUS", -33.9, 151.2),
]

# qid, name, lat, lon. The ids and names are the ones the code looks up; the
# positions are rounded to the nearest half degree.
CHOKEPOINTS = [
    ("Q899", "Suez Canal", 30.5, 32.5), ("Q7350", "Panama Canal", 9.0, -80.0),
    ("Q35958", "Bosporus", 41.0, 29.0), ("Q83318", "Bab-el-Mandeb", 12.5, 43.5),
    ("Q48359", "Strait of Malacca", 3.0, 101.0),
    ("Q79883", "Strait of Hormuz", 26.5, 56.5),
    ("Q4092", "Cape of Good Hope", -34.5, 18.5),
    ("Q36124", "Strait of Gibraltar", 36.0, -5.5), ("Q104662", "Oresund", 56.0, 12.5),
    ("Q48365", "Strait of Magellan", -54.0, -71.0),
]

ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII",
         "XIII", "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX", "XXI"]
# First HS chapter of each section, I to XXI.
SECTION_STARTS = [1, 6, 15, 16, 25, 28, 39, 41, 44, 47, 50, 64, 68, 71, 72, 84,
                  86, 90, 93, 94, 97]


def section_of(chapter: int) -> str:
    index = max(i for i, start in enumerate(SECTION_STARTS) if chapter >= start)
    return ROMAN[index]


def locode_coords(lat: float, lon: float) -> str:
    """(51.9, 4.1) -> `5154N 00406E`, the format UN/LOCODE uses."""
    def part(value: float, width: int, plus: str, minus: str) -> str:
        minutes = round(abs(value) * 60)
        return f"{minutes // 60:0{width}d}{minutes % 60:02d}{plus if value >= 0 else minus}"
    return f"{part(lat, 2, 'N', 'S')} {part(lon, 3, 'E', 'W')}"


def port_feature(name: str, rank: int, ne_id: int, lat: float, lon: float,
                 website: str | None = None) -> dict:
    return {"type": "Feature",
            "properties": {"name": name, "scalerank": rank, "ne_id": ne_id,
                           "website": website},
            "geometry": {"type": "Point", "coordinates": [lon, lat]}}


def write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def write_raw(raw_dir: Path) -> Path:
    raw_dir.mkdir(parents=True, exist_ok=True)

    def path(key: str) -> Path:
        return raw_dir / SOURCES[key]["file"]

    write_csv(path("countries"),
              ["ISO3166-1-Alpha-3", "ISO3166-1-Alpha-2", "CLDR display name",
               "official_name_en", "Region Name", "Sub-region Name", "Capital",
               "Land Locked Developing Countries (LLDC)"],
              [[iso3, iso2, name, name, region, "", "", lldc]
               for iso3, iso2, name, region, lldc in COUNTRIES])

    airport_header = ["id", "ident", "type", "name", "latitude_deg", "longitude_deg",
                      "elevation_ft", "iso_country", "municipality", "icao_code",
                      "iata_code"]
    airports = []
    for n, (iso3, iso2, name, _, _) in enumerate(COUNTRIES):
        lat, lon = AIRPORT_AT.get(iso3, (10.0 + n, 20.0 + n))
        airports.append([n, f"T{n:03d}", "large_airport", f"Test Airport {iso3}",
                         lat, lon, 100, iso2, name, f"TT{n:02d}", f"T{n:02d}"])
    airports.append([900, "SMALL", "small_airport", "Too small", 1, 1, 1, "US", "", "", "ZZZ"])
    airports.append([901, "NOIATA", "large_airport", "No code", 1, 1, 1, "US", "", "", ""])
    airports.append([902, "NOWHERE", "large_airport", "Unknown land", 1, 1, 1, "XK", "", "",
                     "XKX"])
    write_csv(path("airports"), airport_header, airports)

    worldbank = {code: [] for code in WB_INDICATORS}
    for n, (iso3, *_rest) in enumerate(COUNTRIES):
        if iso3 == "BOL":
            continue                      # an economy with no scores at all
        worldbank["LP.LPI.OVRL.XQ"] += [
            {"iso3": iso3, "year": 2018, "value": 1.0},      # older, must lose
            {"iso3": iso3, "year": 2022, "value": 2.0 + 0.1 * n},
        ]
        worldbank["IS.SHP.GOOD.TU"].append(
            {"iso3": iso3, "year": 2023, "value": 1000000.0 * (n + 1)})
    path("worldbank").write_text(json.dumps(worldbank), encoding="utf-8")

    iso2_of = {iso3: iso2 for iso3, iso2, *_ in COUNTRIES}
    features, locodes = [], []
    seen: dict[str, int] = {}
    for n, (iso3, lat, lon) in enumerate(PORTS):
        seen[iso3] = seen.get(iso3, 0) + 1
        name = f"Testport {iso3}-{seen[iso3]}"
        features.append(port_feature(name, 3 + n % 6, 1000 + n, lat, lon))
        # A town a kilometre off, so that the nearest location is NOT the port
        # itself -- as it often is not in the real data.
        locodes.append([iso2_of[iso3], f"N{n:02d}", f"Neartown {n}", f"Neartown {n}",
                        "--3-----", locode_coords(lat + 0.01, lon)])
        if n % 2 == 0:      # only every other port is in UN/LOCODE by name
            locodes.append([iso2_of[iso3], f"T{n:02d}", name, name, "1-------",
                            locode_coords(lat + 0.04, lon)])
    features += [
        port_feature("Testport CHN-1", 8, 2000, 31.0, 122.05),    # listed twice
        port_feature("Test Nowhere Port", 8, 2001, -50.0, -140.0),  # nothing near
        port_feature("Testport Unlisted", 8, 2002, -40.0, -150.0),  # unknown country
        port_feature('Test "Quoted" Port', 7, 2003, -32.9, 151.8, "example.org"),
    ]
    locodes.append(["XK", "ZZZ", "Unlisted", "Unlisted", "1-------",
                    locode_coords(-40.0, -150.0)])
    locodes.append(["AU", "QQQ", "Quoted", "Quoted", "1-------",
                    locode_coords(-32.9, 151.8)])
    locodes.append(["AU", "NOC", "No coordinates", "No coordinates", "1-------", ""])
    path("ports").write_text(
        json.dumps({"type": "FeatureCollection", "features": features}), encoding="utf-8")
    write_csv(path("locodes"), ["Country", "Location", "Name", "NameWoDiacritics",
                                "Function", "Coordinates"], locodes)

    path("chokepoints").write_text(json.dumps(
        [{"qid": qid, "name": name, "wikidata_label": name, "lat": lat, "lon": lon}
         for qid, name, lat, lon in CHOKEPOINTS]), encoding="utf-8")

    chapters = sorted({int(fam["hs"]) for fam in FAMILIES}
                      | {int(part[1]) for fam in FAMILIES for part in fam["parts"]}
                      | {int(raw[1]) for fam in FAMILIES for part in fam["parts"]
                         for raw in part[3]})
    hs_rows = [[section_of(ch), f"{ch:02d}", f"Test chapter {ch:02d}", "TOTAL", 2]
               for ch in chapters]
    hs_rows.append([section_of(chapters[0]), f"{chapters[0]:02d}01", "A heading",
                    f"{chapters[0]:02d}", 4])                  # not a chapter
    hs_rows.append(["TOTAL", "99", "Not specified", "TOTAL", 2])   # no section
    write_csv(path("hs_codes"), ["section", "hscode", "description", "parent", "level"],
              hs_rows)
    write_csv(path("hs_sections"), ["section", "name"],
              [[r, f"Test section {r}"] for r in ROMAN])
    return raw_dir
