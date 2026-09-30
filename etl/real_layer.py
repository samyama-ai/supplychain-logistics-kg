"""The real layer: everything that comes from a public source.

Reads data/raw/ (written by etl/download_data.py) and returns nodes and edges.
Every node and edge built here is stamped `provenance: real`, and every node
carries the URL of the dataset it came from. Nothing in this file invents a
value: a field the source leaves blank stays absent from the graph.

The real layer is PLACES AND CLASSIFICATIONS ONLY: countries and their World
Bank scores, ports, chokepoints, airports and product codes. It holds no
traffic, no trade flows and no events, because no source for those is free of
restrictions on use. Those are generated -- see etl/generate.py.

Rows that cannot be joined are DROPPED AND COUNTED, never patched. `build()`
returns the counts so a shrinking join is visible rather than silent.
"""
from __future__ import annotations

import csv
import json
import math
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

from etl.download_data import RAW_DIR, SOURCES, WB_INDICATORS
from etl.helpers import REAL, edge, node, to_float, to_int

ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8,
         "IX": 9, "X": 10, "XI": 11, "XII": 12, "XIII": 13, "XIV": 14, "XV": 15,
         "XVI": 16, "XVII": 17, "XVIII": 18, "XIX": 19, "XX": 20, "XXI": 21}

# A port takes its country from the nearest UN/LOCODE location. Past this
# distance the nearest location says nothing reliable about the port.
COUNTRY_MATCH_KM = 50.0
LOCODE_COORDS = re.compile(r"(\d{2})(\d{2})([NS]) (\d{3})(\d{2})([EW])")


def src_url(key: str) -> str:
    return SOURCES[key]["page"]


def read_json(raw_dir: Path, key: str):
    return json.loads((raw_dir / SOURCES[key]["file"]).read_text(encoding="utf-8"))


def read_csv(raw_dir: Path, key: str) -> list[dict]:
    with (raw_dir / SOURCES[key]["file"]).open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 6371.0 * 2 * math.asin(math.sqrt(a))


def plain(text: str) -> str:
    """`Kérkira (Corfu)` -> `kerkira corfu`, for comparing names across sources."""
    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", folded.lower()).strip()


def parse_locode_coords(text: str) -> tuple[float, float] | None:
    """`5155N 00430E` -> (51.917, 4.5). Degrees and minutes, no seconds."""
    match = LOCODE_COORDS.fullmatch(text.strip())
    if not match:
        return None
    lat = int(match[1]) + int(match[2]) / 60
    lon = int(match[4]) + int(match[5]) / 60
    return (lat if match[3] == "N" else -lat, lon if match[6] == "E" else -lon)


# --------------------------------------------------------------------------
# builders, one per label
# --------------------------------------------------------------------------

def latest_indicators(worldbank: dict) -> dict[str, dict]:
    """iso3 -> {property: value, property_year: year}, the newest value of each.

    The year is stored beside every value because the indicators stop in
    different years -- the Logistics Performance Index was last run in 2022,
    liner connectivity in 2021 -- and a score with no year invites comparison
    with one from a different decade.
    """
    out: dict[str, dict] = defaultdict(dict)
    for code, prop in WB_INDICATORS.items():
        newest: dict[str, dict] = {}
        for row in worldbank.get(code, []):
            seen = newest.get(row["iso3"])
            if seen is None or row["year"] > seen["year"]:
                newest[row["iso3"]] = row
        for iso3, row in newest.items():
            value = row["value"]
            out[iso3][prop] = int(value) if prop == "container_teu" else round(value, 3)
            out[iso3][f"{prop}_year"] = row["year"]
    return out


def build_countries(raw_dir: Path) -> tuple[list[dict], dict[str, str]]:
    indicators = latest_indicators(read_json(raw_dir, "worldbank"))
    nodes, iso2_to_iso3 = [], {}
    for row in read_csv(raw_dir, "countries"):
        iso3 = row["ISO3166-1-Alpha-3"]
        if not iso3:
            continue
        iso2_to_iso3[row["ISO3166-1-Alpha-2"]] = iso3
        nodes.append(node(
            "Country", f"country:{iso3}", REAL, src_url("countries"),
            iso3=iso3,
            iso2=row["ISO3166-1-Alpha-2"] or None,
            name=row["CLDR display name"] or row["official_name_en"] or iso3,
            official_name=row["official_name_en"] or None,
            region=row["Region Name"] or None,
            sub_region=row["Sub-region Name"] or None,
            capital=row["Capital"] or None,
            landlocked_developing=row["Land Locked Developing Countries (LLDC)"] == "x",
            **indicators.get(iso3, {}),
        ))
    return nodes, iso2_to_iso3


def build_industries(raw_dir: Path) -> list[dict]:
    """One node per HS section -- the 21 broad groups of traded goods."""
    return [
        node("Industry", f"industry:{ROMAN[row['section']]:02d}", REAL,
             src_url("hs_sections"), hs_section=ROMAN[row["section"]],
             hs_section_roman=row["section"], name=row["name"].strip())
        for row in read_csv(raw_dir, "hs_sections")
    ]


def build_product_categories(raw_dir: Path, industries: set[str], report: dict):
    """One node per two-digit HS chapter, each tied to its section."""
    nodes, edges = [], []
    for row in read_csv(raw_dir, "hs_codes"):
        if row["level"] != "2":
            continue
        industry_id = f"industry:{ROMAN.get(row['section'], 0):02d}"
        if industry_id not in industries:
            # Chapter 99, "commodities not specified according to kind", is a
            # UN Comtrade reporting bucket with no HS section. Not a product.
            report["hs_chapters_dropped_no_section"] += 1
            continue
        category_id = f"hs:{row['hscode']}"
        nodes.append(node("ProductCategory", category_id, REAL, src_url("hs_codes"),
                          hs_chapter=row["hscode"], name=row["description"],
                          hs_section=ROMAN[row["section"]]))
        edges.append(edge("PART_OF", category_id, industry_id, REAL))
    return nodes, edges


class LocodeIndex:
    """UN/LOCODE locations that have coordinates, findable by position."""

    def __init__(self, rows: list[dict]):
        self.cells: dict[tuple[int, int], list[tuple]] = defaultdict(list)
        self.size = 0
        for row in rows:
            coords = parse_locode_coords(row["Coordinates"] or "")
            if coords is None or not row["Country"]:
                continue
            is_port = bool(row["Function"]) and row["Function"][0] == "1"
            entry = (coords[0], coords[1], row["Country"], row["Location"],
                     plain(row["NameWoDiacritics"] or row["Name"]), is_port)
            self.cells[(math.floor(coords[0]), math.floor(coords[1]))].append(entry)
            self.size += 1

    def near(self, lat: float, lon: float):
        """Every location in the surrounding cells, nearest first, with distance."""
        found = []
        for dlat in (-1, 0, 1):
            for dlon in (-1, 0, 1):
                cell = (math.floor(lat) + dlat, (math.floor(lon) + dlon + 180) % 360 - 180)
                for entry in self.cells.get(cell, ()):
                    found.append((haversine_km(lat, lon, entry[0], entry[1]), entry))
        return sorted(found, key=lambda item: (item[0], item[1][2], item[1][3]))


def build_ports(raw_dir: Path, iso2_to_iso3: dict[str, str], report: dict):
    """Natural Earth's ports, each given a country by the nearest UN/LOCODE place.

    Natural Earth has the port's name, position and rank but no country, and
    UN/LOCODE has the country but no rank. The port keeps Natural Earth's name
    and position. It takes the COUNTRY of the nearest UN/LOCODE location within
    50 km, and the CODE only where that source also lists a port of the same
    name in that country -- the nearest location is often a neighbouring town.
    """
    index = LocodeIndex(read_csv(raw_dir, "locodes"))
    nodes, edges = [], []
    seen: set[tuple[str, str]] = set()
    # Best rank first, so that where Natural Earth lists a port more than once
    # the entry kept is the most prominent one.
    features = sorted(read_json(raw_dir, "ports")["features"],
                      key=lambda f: (f["properties"].get("scalerank") or 99,
                                     f["properties"]["ne_id"]))
    for feature in features:
        props = feature["properties"]
        lon, lat = feature["geometry"]["coordinates"][:2]
        nearby = [hit for hit in index.near(lat, lon) if hit[0] <= COUNTRY_MATCH_KM]
        if not nearby:
            report["ports_dropped_no_country_within_50km"] += 1
            continue
        iso3 = iso2_to_iso3.get(nearby[0][1][2])
        if iso3 is None:
            report["ports_dropped_unknown_country"] += 1
            continue
        if (props["name"], iso3) in seen:
            report["ports_dropped_listed_twice"] += 1
            continue
        seen.add((props["name"], iso3))
        wanted = plain(props["name"])
        code = next((f"{e[2]}{e[3]}" for _, e in nearby
                     if e[5] and e[4] == wanted and e[2] == nearby[0][1][2]), None)
        node_id = f"port:{props['ne_id']}"
        nodes.append(node(
            "Port", node_id, REAL, src_url("ports"),
            name=props["name"], iso3=iso3, locode=code,
            lat=round(lat, 5), lon=round(lon, 5),
            scale_rank=to_int(props.get("scalerank")),
            website=props.get("website") or None,
            country_source=src_url("locodes"),
            country_match_km=round(nearby[0][0], 1),
        ))
        edges.append(edge("LOCATED_IN", node_id, f"country:{iso3}", REAL))
    return nodes, edges


def build_chokepoints(raw_dir: Path) -> list[dict]:
    return [
        node("Chokepoint", f"chokepoint:{row['qid']}", REAL,
             f"https://www.wikidata.org/wiki/{row['qid']}",
             wikidata_id=row["qid"], name=row["name"],
             lat=round(row["lat"], 5), lon=round(row["lon"], 5))
        for row in read_json(raw_dir, "chokepoints")
    ]


def build_airports(raw_dir: Path, iso2_to_iso3: dict[str, str], report: dict):
    """Large airports with an IATA code -- the ones that carry air freight."""
    nodes, edges = [], []
    for row in read_csv(raw_dir, "airports"):
        if row["type"] != "large_airport" or not row["iata_code"]:
            continue
        iso3 = iso2_to_iso3.get(row["iso_country"])
        if iso3 is None:
            report["airports_dropped_unknown_country"] += 1
            continue
        node_id = f"airport:{row['iata_code']}"
        nodes.append(node(
            "Airport", node_id, REAL, src_url("airports"),
            iata=row["iata_code"], icao=row["icao_code"] or None, name=row["name"],
            city=row["municipality"] or None, iso3=iso3,
            lat=to_float(row["latitude_deg"]), lon=to_float(row["longitude_deg"]),
            elevation_ft=to_int(row["elevation_ft"]),
        ))
        edges.append(edge("LOCATED_IN", node_id, f"country:{iso3}", REAL))
    return nodes, edges


# --------------------------------------------------------------------------

def build(raw_dir: Path = RAW_DIR):
    """Returns (nodes, edges, dropped)."""
    report: dict[str, int] = defaultdict(int)

    countries, iso2_to_iso3 = build_countries(raw_dir)
    industries = build_industries(raw_dir)
    categories, category_edges = build_product_categories(
        raw_dir, {n["id"] for n in industries}, report)
    ports, port_edges = build_ports(raw_dir, iso2_to_iso3, report)
    chokepoints = build_chokepoints(raw_dir)
    airports, airport_edges = build_airports(raw_dir, iso2_to_iso3, report)

    nodes = countries + industries + categories + ports + chokepoints + airports
    edges = category_edges + port_edges + airport_edges
    return nodes, edges, dict(report)
