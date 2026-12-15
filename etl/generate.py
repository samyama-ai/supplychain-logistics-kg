"""The generated layer: everything no unrestricted source publishes.

Sea lanes and their traffic, disruptions, trade dependencies, and the whole
supply chain -- who buys what from whom, which order went on which vessel,
what a warehouse holds. Some of this is published, but only under terms that
restrict its use, and this graph is built to be shown in public. So all of it
is GENERATED, deterministically from a seed, and every node and edge built
here is stamped `provenance: synthetic`.

WHAT THIS LAYER DEMONSTRATES, IT DOES NOT REPORT. Company and carrier names are
coined. Disruptions are scenarios, named as such, with invented dates. A query
over this layer shows the kind of question the graph answers; its numbers say
nothing about any real firm, event or trade flow.

The generated layer is anchored on the real one wherever a real value exists:

  * companies are placed in real countries, weighted by the square root of
    the World Bank's container traffic figure for each;
  * shipments leave and arrive at real ports and airports;
  * a sea distance is measured between real coordinates, through the real
    positions of the chokepoints on the route;
  * products are classified under real HS chapters.

Everything that happens BETWEEN those places is invented, and internally
consistent: monthly chokepoint traffic and each country's dependence on a port
are counted from the generated shipments, not drawn separately, so every
figure in the graph agrees with every other.

Routing through chokepoints is RULE-BASED: ports are sorted into sea basins by
coordinates and the route is the shortest path over a small graph of basins
(SEA_LEGS). It is right about Suez, Panama and Hormuz and approximate
elsewhere. See docs/data-provenance.md.
"""
from __future__ import annotations

import heapq
import math
from collections import Counter, defaultdict
from datetime import date, timedelta

from etl.helpers import (
    GENERATED_SOURCE,
    SYNTHETIC,
    edge,
    node,
    rid,
    seeded,
    weighted_pick,
)
from etl.real_layer import haversine_km

DEFAULT_SEED = 20260929

# The generated world runs from WINDOW_START to AS_OF. AS_OF is a constant, not
# today's date: the same seed must give the same graph next month.
WINDOW_START = date(2023, 1, 1)
AS_OF = date(2026, 8, 31)

SEA_KM_PER_DAY = 890.0      # about 20 knots
ROAD_KM_PER_DAY = 600.0
PORT_HANDLING_DAYS = 2
# A ship does not sail the great circle. Applied to every sea leg.
SEA_DETOUR = 1.15

COUNTS = {"supplier": 320, "manufacturer": 90, "distributor": 110, "retailer": 80}
PURCHASE_ORDERS = 9000
CARRIERS = {"ocean": 24, "air": 8, "road": 12}
PORT_EVENTS = 60
# Economies always given a supplier, a distributor and a retailer, whatever the
# scale. Austria is landlocked, and the question "which foreign ports does a
# landlocked economy depend on" needs one that is certain to have trade.
ANCHOR_ECONOMIES = ("AUT",)
# Gateway ports chosen by hand, where Natural Earth's rank picks badly. The
# rank is cartographic, so left alone it sends India's trade through
# Pondicherry and none through Jawaharlal Nehru Port. These are the ports on
# India's list of major ports that Natural Earth has, under the names it uses.
# This is a judgement about which ports to use, not a traffic figure: every
# port named here is given the same weight.
GATEWAY_PORTS = {
    "IND": ("Jawaharlal Nehru Port", "Bombay", "Kandla", "Mangalore", "Cochin",
            "Tuticorin", "Madras", "Visakhapatnam", "Calcutta"),
}
LANES_PER_PORT = 8
DEPENDENCIES_PER_COUNTRY = 10

# --------------------------------------------------------------------------
# Products. HS chapters are real; the families and their bills of materials
# are illustrative. (name, hs_chapter, kind, inputs)
# --------------------------------------------------------------------------
FAMILIES = [
    {"name": "Passenger car tyre", "hs": "40", "cost": 58.0, "kg": 9.5, "air": False,
     "parts": [("Natural rubber sheet", "40", "raw", []),
               ("Synthetic rubber", "40", "raw", []),
               ("Carbon black", "28", "raw", []),
               ("Steel tyre cord", "73", "component", [("Steel wire rod", "72", "raw")])]},
    {"name": "Electric motor", "hs": "85", "cost": 210.0, "kg": 18.0, "air": False,
     "parts": [("Enamelled copper wire", "85", "component", [("Copper cathode", "74", "raw")]),
               ("Electrical steel sheet", "72", "raw", []),
               ("Ball bearing", "84", "component", []),
               ("Aluminium motor housing", "76", "component",
                [("Aluminium ingot", "76", "raw")])]},
    {"name": "Cotton T-shirt", "hs": "61", "cost": 4.2, "kg": 0.2, "air": True,
     "parts": [("Knitted cotton fabric", "60", "component",
                [("Cotton yarn", "52", "raw")]),
               ("Reactive dye", "32", "raw", []),
               ("Sewing thread", "54", "component", [])]},
    {"name": "Lithium-ion battery pack", "hs": "85", "cost": 640.0, "kg": 28.0, "air": False,
     "parts": [("Lithium-ion cell", "85", "component",
                [("Lithium carbonate", "28", "raw"), ("Copper foil", "74", "raw")]),
               ("Battery management board", "85", "component", []),
               ("Aluminium battery casing", "76", "component", [])]},
    {"name": "Generic tablets, blister pack", "hs": "30", "cost": 12.0, "kg": 0.1, "air": True,
     "parts": [("Active pharmaceutical ingredient", "29", "raw", []),
               ("Maize starch excipient", "11", "raw", []),
               ("Aluminium blister foil", "76", "component", []),
               ("PVC blister film", "39", "component", [])]},
    {"name": "Bottled fruit juice", "hs": "20", "cost": 1.1, "kg": 1.05, "air": False,
     "parts": [("Fruit juice concentrate", "20", "raw", []),
               ("Refined cane sugar", "17", "raw", []),
               ("PET bottle preform", "39", "component", [("PET resin", "39", "raw")]),
               ("Corrugated carton", "48", "component", [])]},
    {"name": "Office chair", "hs": "94", "cost": 74.0, "kg": 14.0, "air": False,
     "parts": [("Steel tube", "73", "component", [("Hot-rolled steel coil", "72", "raw")]),
               ("Polypropylene granules", "39", "raw", []),
               ("Upholstery fabric", "59", "component", []),
               ("Gas lift cylinder", "84", "component", [])]},
    {"name": "Household refrigerator", "hs": "84", "cost": 330.0, "kg": 62.0, "air": False,
     "parts": [("Hermetic compressor", "84", "component", []),
               ("Cold-rolled steel sheet", "72", "raw", []),
               ("Polyurethane foam system", "39", "raw", []),
               ("Copper tube", "74", "component", [])]},
    {"name": "City bicycle", "hs": "87", "cost": 145.0, "kg": 15.5, "air": False,
     "parts": [("Aluminium bicycle frame", "87", "component",
                [("Aluminium extrusion", "76", "raw")]),
               ("Bicycle tyre", "40", "component", []),
               ("Roller chain", "73", "component", []),
               ("Saddle", "87", "component", [])]},
    {"name": "Laptop computer", "hs": "84", "cost": 520.0, "kg": 1.9, "air": True,
     "parts": [("Display panel", "85", "component", []),
               ("Printed circuit assembly", "85", "component", []),
               ("Laptop battery", "85", "component", []),
               ("Aluminium laptop casing", "76", "component", []),
               ("Solid-state drive", "84", "component", [])]},
    {"name": "Compound fertiliser", "hs": "31", "cost": 0.45, "kg": 1.0, "air": False,
     "parts": [("Anhydrous ammonia", "28", "raw", []),
               ("Potassium chloride", "31", "raw", []),
               ("Phosphate rock", "25", "raw", [])]},
    {"name": "Instant coffee, glass jar", "hs": "21", "cost": 3.9, "kg": 0.45, "air": False,
     "parts": [("Green coffee beans", "09", "raw", []),
               ("Glass jar", "70", "component", []),
               ("Closure lid", "83", "component", [])]},
    {"name": "Solar panel", "hs": "85", "cost": 96.0, "kg": 21.0, "air": False,
     "parts": [("Solar cell", "85", "component", [("Polysilicon", "28", "raw")]),
               ("Tempered solar glass", "70", "component", []),
               ("Aluminium panel frame", "76", "component", []),
               ("Junction box", "85", "component", [])]},
    {"name": "Running shoes", "hs": "64", "cost": 19.0, "kg": 0.8, "air": True,
     "parts": [("EVA foam midsole", "64", "component", [("EVA copolymer", "39", "raw")]),
               ("Rubber outsole", "40", "component", []),
               ("Knitted shoe upper", "60", "component", [])]},
    {"name": "Plywood panel", "hs": "44", "cost": 17.0, "kg": 24.0, "air": False,
     "parts": [("Hardwood veneer log", "44", "raw", []),
               ("Phenolic adhesive resin", "39", "raw", [])]},
]
VARIANTS = ["Standard", "Plus", "Pro"]

FACILITY_KINDS = {
    "supplier": ["warehouse"],
    "manufacturer": ["plant", "plant", "warehouse"],
    "distributor": ["distribution_center", "distribution_center", "cross_dock"],
    "retailer": ["distribution_center"],
}
ROLE_SUFFIX = {
    "supplier": ["Materials", "Components", "Industries", "Supply", "Works"],
    "manufacturer": ["Manufacturing", "Industries", "Products", "Works"],
    "distributor": ["Distribution", "Trading", "Wholesale"],
    "retailer": ["Retail", "Stores", "Mart"],
}
CARRIER_SUFFIX = {"ocean": ["Line", "Shipping", "Container Line"],
                  "air": ["Air Cargo", "Airfreight"],
                  "road": ["Haulage", "Road Freight", "Trucking"]}
NAME_HEAD = ["Zor", "Vel", "Kes", "Nor", "Hal", "Mer", "Tes", "Bral", "Quen", "Dov",
             "Ulm", "Pryn", "Sav", "Tarn", "Ost", "Yar", "Cald", "Fen", "Gry", "Ith",
             "Jor", "Lum", "Mav", "Nyx", "Orv", "Pell", "Rho", "Syl", "Thal", "Vos"]
NAME_TAIL = ["vane", "dris", "mont", "lane", "quist", "ford", "wick", "holm", "tera",
             "vik", "stan", "rell", "gate", "mere", "loft", "brae", "dale", "nor",
             "sund", "port", "hurst", "well", "crest", "field"]

# --------------------------------------------------------------------------
# Sea basins and the legs between them. The distances are round figures used
# only to CHOOSE a route. The distance a shipment records is measured between
# real coordinates along the route chosen.
# --------------------------------------------------------------------------
SEA_LEGS = [
    ("BLACK_SEA", "MED", 1500, ["Bosporus"]),
    ("BALTIC", "N_EUROPE", 1200, ["Oresund"]),
    ("N_EUROPE", "MED", 3500, ["Strait of Gibraltar"]),
    ("MED", "RED_SEA", 2000, ["Suez Canal"]),
    ("RED_SEA", "INDIAN_N", 3000, ["Bab-el-Mandeb"]),
    ("PERSIAN_GULF", "INDIAN_N", 1800, ["Strait of Hormuz"]),
    ("INDIAN_N", "SE_ASIA", 4000, ["Strait of Malacca"]),
    ("INDIAN_N", "E_AFRICA", 4000, []),
    ("INDIAN_N", "OCEANIA", 8000, []),
    ("E_AFRICA", "W_AFRICA", 5000, ["Cape of Good Hope"]),
    ("SE_ASIA", "E_AFRICA", 7000, []),
    ("W_AFRICA", "N_EUROPE", 6500, []),
    ("W_AFRICA", "MED", 5500, ["Strait of Gibraltar"]),
    ("SE_ASIA", "E_ASIA", 3000, []),
    ("SE_ASIA", "OCEANIA", 6000, []),
    ("E_ASIA", "OCEANIA", 8000, []),
    ("E_ASIA", "NA_WEST", 9500, []),
    ("SE_ASIA", "NA_WEST", 13000, []),
    ("OCEANIA", "NA_WEST", 12000, []),
    ("OCEANIA", "SA_WEST", 11000, []),
    ("E_ASIA", "SA_WEST", 17000, []),
    ("NA_WEST", "NA_EAST", 8000, ["Panama Canal"]),
    ("NA_WEST", "SA_WEST", 7000, []),
    ("SA_WEST", "NA_EAST", 6000, ["Panama Canal"]),
    ("SA_WEST", "SA_EAST", 7000, ["Strait of Magellan"]),
    ("NA_EAST", "SA_EAST", 8000, []),
    ("NA_EAST", "N_EUROPE", 6500, []),
    ("NA_EAST", "MED", 8000, ["Strait of Gibraltar"]),
    ("NA_EAST", "W_AFRICA", 8000, []),
    ("SA_EAST", "W_AFRICA", 6000, []),
    ("SA_EAST", "N_EUROPE", 10000, []),
    ("SA_EAST", "MED", 10000, ["Strait of Gibraltar"]),
    ("SA_EAST", "E_AFRICA", 7500, ["Cape of Good Hope"]),
]
# Closing these sends traffic the long way round rather than holding it.
DIVERTIBLE = {"Suez Canal", "Bab-el-Mandeb"}

# Scenario disruptions at chokepoints. The dates are INVENTED and deliberately
# do not match any real event. `None` as the end means still in force at AS_OF.
CHOKEPOINT_SCENARIOS = [
    {"name": "Scenario: Red Sea route disrupted", "kind": "disruption",
     "targets": ["Bab-el-Mandeb", "Suez Canal"],
     "start": date(2024, 6, 1), "end": None},
    {"name": "Scenario: Panama Canal draught restrictions", "kind": "restriction",
     "targets": ["Panama Canal"],
     "start": date(2023, 8, 1), "end": date(2024, 3, 31)},
    {"name": "Scenario: Strait of Hormuz transit delays", "kind": "restriction",
     "targets": ["Strait of Hormuz"],
     "start": date(2026, 5, 1), "end": None},
]
PORT_EVENT_KINDS = ["storm", "strike", "flood", "congestion", "earthquake"]


def basin(lat: float, lon: float, region: str | None) -> str:
    """Which sea a port faces, from its coordinates. Approximate by design.

    `region` is the UN region of the port's country: Europe, Africa, Americas,
    Asia or Oceania.
    """
    if 41.0 <= lat <= 47.5 and 27.4 <= lon <= 42.0:
        return "BLACK_SEA"
    if 53.5 <= lat <= 66.0 and 12.6 <= lon <= 31.0:
        return "BALTIC"
    if 23.5 <= lat <= 31.0 and 47.0 <= lon < 56.3:
        return "PERSIAN_GULF"
    if 12.5 <= lat < 30.0 and 32.0 <= lon <= 43.5:
        return "RED_SEA"
    if 30.0 <= lat <= 46.0 and -5.6 <= lon <= 36.5 and not (lat > 42.5 and lon < 3.0):
        return "MED"
    if region == "Europe" and lon < 60.0:
        return "N_EUROPE"
    if region == "Africa":
        return "W_AFRICA" if lon < 20.0 else "E_AFRICA"
    if region == "Americas":
        if lat >= 12.5:
            return "NA_WEST" if lon < -100.0 else "NA_EAST"
        return "SA_WEST" if (lon < -69.5 and lat < 8.5) else "SA_EAST"
    # Asia, Oceania, and Russia's Pacific coast
    if region == "Oceania" or lon < -30.0 or lon >= 150.0 or (lat < -9.0 and lon > 110.0):
        return "OCEANIA"
    if lon < 92.0:
        return "INDIAN_N"
    if lat >= 20.0:
        return "E_ASIA"
    return "SE_ASIA"


def sea_route(origin: str, dest: str, blocked: frozenset = frozenset()):
    """Shortest path over SEA_LEGS. Returns (km, [chokepoint names]) or None."""
    if origin == dest:
        return 0.0, []
    graph: dict[str, list] = defaultdict(list)
    for a, b, km, straits in SEA_LEGS:
        if blocked.intersection(straits):
            continue
        graph[a].append((b, km, straits))
        graph[b].append((a, km, list(reversed(straits))))
    queue = [(0.0, origin, [])]
    seen: set[str] = set()
    while queue:
        km, here, straits = heapq.heappop(queue)
        if here == dest:
            return km, straits
        if here in seen:
            continue
        seen.add(here)
        for nxt, leg_km, leg_straits in graph[here]:
            if nxt not in seen:
                heapq.heappush(queue, (km + leg_km, nxt, straits + leg_straits))
    return None


def parse_date(text: str | None) -> date | None:
    return date.fromisoformat(text) if text else None


# --------------------------------------------------------------------------
# the real layer, as the generator reads it
# --------------------------------------------------------------------------

class World:
    """The parts of the real layer the generator reads. Nothing here is written."""

    def __init__(self, real_nodes: list[dict]):
        by_label: dict[str, list[dict]] = defaultdict(list)
        for n in real_nodes:
            by_label[n["_label"]].append(n)
        self.by_id = {n["id"]: n for n in real_nodes}
        self.categories = {n["hs_chapter"]: n["id"] for n in by_label["ProductCategory"]}
        self.chokepoint = {n["name"]: n for n in by_label["Chokepoint"]}
        self.region = {n["iso3"]: n.get("region") for n in by_label["Country"]}

        named = {s for _, _, _, straits in SEA_LEGS for s in straits}
        named |= {t for s in CHOKEPOINT_SCENARIOS for t in s["targets"]}
        unknown = named - set(self.chokepoint)
        if unknown:
            raise ValueError(f"chokepoints named but not in the data: {sorted(unknown)}")

        self.ports = sorted(by_label["Port"], key=lambda p: p["id"])
        self.ports_in: dict[str, list[dict]] = defaultdict(list)
        for p in self.ports:
            self.ports_in[p["iso3"]].append(p)
        self.airports_in: dict[str, list[dict]] = defaultdict(list)
        for a in sorted(by_label["Airport"], key=lambda a: a["id"]):
            if a["lat"] is not None:
                self.airports_in[a["iso3"]].append(a)
        self.basin_of = {p["id"]: basin(p["lat"], p["lon"], self.region.get(p["iso3"]))
                         for p in self.ports}

        # An economy with no port of its own ships through the nearest foreign
        # ones, measured from its airports -- Switzerland through the ports of
        # its neighbours.
        self.gateways: dict[str, list[tuple[dict, float]]] = {}
        for iso3 in sorted(set(self.ports_in) | set(self.airports_in)):
            own = self.ports_in.get(iso3)
            chosen = [p for p in own or [] if p["name"] in GATEWAY_PORTS.get(iso3, ())]
            if chosen:
                self.gateways[iso3] = [(p, 1.0) for p in chosen]
                continue
            if own:
                ranked = sorted(own, key=lambda p: (p["scale_rank"] or 9, p["id"]))[:6]
                self.gateways[iso3] = [(p, self.weight(p)) for p in ranked]
                continue
            fields = self.airports_in[iso3]
            lat = sum(a["lat"] for a in fields) / len(fields)
            lon = sum(a["lon"] for a in fields) / len(fields)
            nearest = sorted(self.ports, key=lambda p: (
                haversine_km(lat, lon, p["lat"], p["lon"]), p["id"]))[:4]
            self.gateways[iso3] = [(p, self.weight(p)) for p in nearest]

        # Where companies are: by the World Bank's container traffic where it
        # has a figure, and a small flat weight where it does not. The square
        # root is taken because the raw figure would put a third of all
        # companies in one country.
        self.country_weight = {}
        for iso3 in self.gateways:
            teu = self.by_id[f"country:{iso3}"].get("container_teu")
            self.country_weight[iso3] = math.sqrt(float(teu)) if teu else 500.0

    @staticmethod
    def weight(port: dict) -> float:
        """Natural Earth's rank is cartographic, not a traffic figure. It is
        used as a mild preference, no more: rank 3 is 6 times rank 8."""
        return float(9 - min(port["scale_rank"] or 8, 8))

    def voyage(self, origin: dict, dest: dict, blocked: frozenset = frozenset()):
        """(distance_km, [chokepoint names]) for a voyage between two ports.

        The route is chosen over SEA_LEGS. The distance is then measured
        between real coordinates: port to chokepoint to chokepoint to port.
        """
        route = sea_route(self.basin_of[origin["id"]], self.basin_of[dest["id"]], blocked)
        straits = list(route[1]) if route else []
        points = [(origin["lat"], origin["lon"])]
        points += [(self.chokepoint[s]["lat"], self.chokepoint[s]["lon"]) for s in straits]
        points.append((dest["lat"], dest["lon"]))
        km = sum(haversine_km(*a, *b) for a, b in zip(points, points[1:], strict=False))
        return round(km * SEA_DETOUR, 1), straits


# --------------------------------------------------------------------------
# the generator
# --------------------------------------------------------------------------

def generate(real_nodes: list[dict], seed: int = DEFAULT_SEED, scale: float = 1.0):
    """Returns (nodes, edges), every one of them stamped synthetic."""
    rng = seeded(seed)
    world = World(real_nodes)
    nodes: list[dict] = []
    edges: list[dict] = []

    def make(label: str, node_id: str, **props) -> dict:
        built = node(label, node_id, SYNTHETIC, GENERATED_SOURCE, **props)
        nodes.append(built)
        return built

    def link(edge_type: str, src: str, dst: str, **props) -> None:
        edges.append(edge(edge_type, src, dst, SYNTHETIC, **props))

    lanes(rng, world, link)
    events = disruptions(rng, world, make, link)

    # ---- products and bills of materials -------------------------------
    products: dict[str, dict] = {}
    family_finished: dict[str, list[str]] = defaultdict(list)
    family_inputs: dict[str, list[str]] = defaultdict(list)   # what a maker buys
    component_inputs: dict[str, list[str]] = defaultdict(list)
    serial = 0

    def add_product(name, hs, kind, family, cost, kg, air):
        nonlocal serial
        key = f"{kind}|{name}"
        if key in products:
            return products[key]["id"]
        if hs not in world.categories:
            raise ValueError(f"{name}: HS chapter {hs} is not in the HS dataset")
        serial += 1
        built = make("Product", rid("product", serial, 4), sku=f"SKU-{serial:04d}",
                     name=name, kind=kind, family=family, hs_chapter=hs,
                     unit_cost_usd=round(cost, 2), unit_weight_kg=round(kg, 2),
                     air_eligible=air)
        products[key] = built
        link("CLASSIFIED_AS", built["id"], world.categories[hs])
        return built["id"]

    for fam in FAMILIES:
        part_ids = []
        for name, hs, kind, inputs in fam["parts"]:
            share = fam["cost"] * rng.uniform(0.08, 0.22)
            part = add_product(name, hs, kind, fam["name"], share,
                               fam["kg"] * rng.uniform(0.05, 0.3), fam["air"])
            part_ids.append(part)
            for in_name, in_hs, in_kind in inputs:
                raw = add_product(in_name, in_hs, in_kind, fam["name"], share * 0.4,
                                  fam["kg"] * rng.uniform(0.05, 0.2), False)
                link("COMPONENT_OF", raw, part, quantity=round(rng.uniform(0.2, 3.0), 2))
                component_inputs[part].append(raw)
        family_inputs[fam["name"]] = part_ids
        for step, variant in enumerate(VARIANTS):
            finished = add_product(f"{fam['name']} {variant}", fam["hs"], "finished_good",
                                   fam["name"], fam["cost"] * (1 + 0.25 * step),
                                   fam["kg"] * (1 + 0.05 * step), fam["air"])
            family_finished[fam["name"]].append(finished)
            for part in part_ids:
                link("COMPONENT_OF", part, finished, quantity=rng.choice([1, 1, 2, 2, 4]))
    product_by_id = {p["id"]: p for p in products.values()}

    # ---- companies ------------------------------------------------------
    countries = sorted(world.country_weight)
    weights = [world.country_weight[c] for c in countries]
    used_names: set[str] = set()

    def coin(suffixes: list[str]) -> str:
        for _ in range(200):
            name = f"{rng.choice(NAME_HEAD)}{rng.choice(NAME_TAIL)} {rng.choice(suffixes)}"
            if name not in used_names:
                used_names.add(name)
                return name
        raise RuntimeError("ran out of distinct coined names; add syllables")

    companies: dict[str, list[dict]] = defaultdict(list)
    supplies: dict[str, list[dict]] = defaultdict(list)     # product -> companies
    makes: dict[str, list[str]] = {}                         # manufacturer -> families

    def offer(company: dict, product: dict) -> None:
        supplies[product["id"]].append(company)
        link("SUPPLIES", company["id"], product["id"],
             lead_time_days=rng.randint(7, 45),
             min_order_qty=rng.choice([50, 100, 500, 1000]),
             unit_price_usd=round(product["unit_cost_usd"] * rng.uniform(1.05, 1.5), 2))

    serial = 0
    purchasable = sorted(p["id"] for p in products.values() if p["kind"] != "finished_good")
    anchors = [iso3 for iso3 in ANCHOR_ECONOMIES if iso3 in world.country_weight]
    for role in ("supplier", "manufacturer", "distributor", "retailer"):
        for index in range(max(4, round(COUNTS[role] * scale))):
            serial += 1
            iso3 = weighted_pick(rng, countries, weights)
            if role != "manufacturer" and index < len(anchors):
                iso3 = anchors[index]
            company = make("Company", rid("company", serial, 5),
                           name=coin(ROLE_SUFFIX[role]), role=role, iso3=iso3,
                           founded=rng.randint(1962, 2019),
                           employees=int(rng.lognormvariate(5.6, 1.1)) + 5,
                           reliability=round(rng.betavariate(8, 2), 3))
            companies[role].append(company)
            link("BASED_IN", company["id"], f"country:{iso3}")
            if role == "supplier":
                lines = rng.sample(purchasable, k=rng.choice([1, 1, 2, 3]))
                company["tier"] = (1 if any(product_by_id[p]["kind"] == "component"
                                            for p in lines) else 2)
                for pid in lines:
                    offer(company, product_by_id[pid])
            elif role == "manufacturer":
                fams = rng.sample([f["name"] for f in FAMILIES], k=rng.choice([1, 1, 2]))
                makes[company["id"]] = fams
                for fam in fams:
                    for pid in family_finished[fam]:
                        offer(company, product_by_id[pid])

    # Every product needs at least two sources, or a purchase order for it has
    # nobody to go to. Finished goods first: at a small --scale a family can
    # end up with no manufacturer at all.
    for fam in (f["name"] for f in FAMILIES):
        makers = [m for m in companies["manufacturer"] if fam in makes[m["id"]]]
        spare = [m for m in companies["manufacturer"] if fam not in makes[m["id"]]]
        while len(makers) < 2 and spare:
            company = spare.pop(rng.randrange(len(spare)))
            makes[company["id"]].append(fam)
            makers.append(company)
            for pid in family_finished[fam]:
                offer(company, product_by_id[pid])
    for pid in purchasable:
        while len(supplies[pid]) < 2:
            company = rng.choice(companies["supplier"])
            if company not in supplies[pid]:
                offer(company, product_by_id[pid])

    # ---- facilities and stock ------------------------------------------
    facilities: dict[str, list[dict]] = defaultdict(list)    # company -> facilities
    serial = 0
    for role in ("supplier", "manufacturer", "distributor", "retailer"):
        for company in companies[role]:
            kinds = FACILITY_KINDS[role]
            for kind in kinds[: rng.randint(1, len(kinds))]:
                serial += 1
                port, _ = rng.choice(world.gateways[company["iso3"]][:3])
                domestic = port["iso3"] == company["iso3"]
                facility = make(
                    "Facility", rid("facility", serial, 5),
                    name=f"{company['name']} {kind.replace('_', ' ')} {serial:05d}",
                    kind=kind, iso3=company["iso3"],
                    capacity_pallets=rng.choice([800, 1500, 3000, 6000, 12000, 25000]),
                    cold_chain=rng.random() < 0.18,
                    gateway_km=(rng.randint(8, 240) if domestic
                                else rng.randint(300, 1400)),
                )
                facilities[company["id"]].append(facility)
                link("OPERATED_BY", facility["id"], company["id"])
                link("LOCATED_IN", facility["id"], f"country:{company['iso3']}")
                link("SERVED_BY", facility["id"], port["id"],
                     distance_km=facility["gateway_km"])
                for pid in stocked(company, kind, supplies, makes, family_inputs,
                                   family_finished, rng):
                    if kind == "plant":
                        link("PRODUCES", facility["id"], pid,
                             units_per_day=rng.choice([200, 500, 1200, 3000]))
                        continue
                    safety = rng.choice([50, 100, 250, 500, 1000])
                    link("STOCKS", facility["id"], pid, safety_stock=safety,
                         on_hand=int(safety * rng.choice([0.2, 0.6, 0.9, 1.4, 2.0, 3.5])))

    # ---- carriers -------------------------------------------------------
    carriers: dict[str, list[dict]] = defaultdict(list)
    serial = 0
    for mode, count in CARRIERS.items():
        for _ in range(count):
            serial += 1
            iso3 = weighted_pick(rng, countries, weights)
            carrier = make("Carrier", rid("carrier", serial, 4),
                           name=coin(CARRIER_SUFFIX[mode]), mode=mode, iso3=iso3,
                           fleet_size=rng.randint(12, 420) if mode != "air"
                           else rng.randint(4, 60),
                           on_time_rate=round(rng.betavariate(9, 2), 3))
            carriers[mode].append(carrier)
            link("BASED_IN", carrier["id"], f"country:{iso3}")

    # ---- purchase orders and shipments ---------------------------------
    buyers = build_buyers(companies, makes, family_inputs, family_finished,
                          component_inputs, supplies)
    tally = Tally()
    span = (AS_OF - WINDOW_START).days
    shipment_serial = 0
    for number in range(1, max(10, round(PURCHASE_ORDERS * scale)) + 1):
        buyer, pid = rng.choice(buyers)
        sources = [c for c in supplies[pid] if c["id"] != buyer["id"]]
        if not sources:
            continue
        supplier = rng.choice(sources)
        product = product_by_id[pid]
        ordered = WINDOW_START + timedelta(days=rng.randint(0, span))
        quantity = rng.choice([100, 250, 500, 1000, 2500, 5000, 10000])
        lead = rng.randint(7, 45)
        po = make("PurchaseOrder", rid("po", number, 6), po_number=f"PO-{number:06d}",
                  order_date=ordered.isoformat(), quantity=quantity,
                  unit_price_usd=round(product["unit_cost_usd"] * rng.uniform(1.05, 1.6), 2),
                  lead_time_days=lead,
                  incoterm=rng.choice(["FOB", "CIF", "DAP", "EXW", "FCA"]))
        po["value_usd"] = round(po["unit_price_usd"] * quantity, 2)
        link("PLACED_BY", po["id"], buyer["id"])
        link("PLACED_WITH", po["id"], supplier["id"])
        link("ORDERS", po["id"], pid)

        parts = 2 if (quantity >= 5000 and rng.random() < 0.3) else 1
        statuses = []
        for part in range(parts):
            shipment_serial += 1
            shipment = build_shipment(
                rng, world, events, make, link, tally, carriers, facilities,
                rid("shipment", shipment_serial, 6), po, supplier, buyer, product,
                quantity // parts, ordered + timedelta(days=lead + 6 * part),
            )
            statuses.append(shipment["status"])
        po["status"] = ("delivered" if all(s == "delivered" for s in statuses)
                        else "open" if all(s == "booked" for s in statuses)
                        else "in_progress")

    tally.write(world, make, link)
    return nodes, edges


def lanes(rng, world: World, link) -> None:
    """Sea lanes between ports: a few neighbours and a few distant hubs each.

    Both ends are real ports; the lane itself is invented. Its distance is
    measured, not invented, but that a service runs on it is an assumption.
    """
    hubs = [p for p in world.ports if (p["scale_rank"] or 9) <= 4]
    for origin in world.ports:
        same_sea = [p for p in world.ports if p["id"] != origin["id"]
                    and world.basin_of[p["id"]] == world.basin_of[origin["id"]]]
        near = sorted(same_sea, key=lambda p: (
            haversine_km(origin["lat"], origin["lon"], p["lat"], p["lon"]), p["id"]))
        far = [p for p in hubs if p["id"] != origin["id"]
               and world.basin_of[p["id"]] != world.basin_of[origin["id"]]]
        chosen = near[: LANES_PER_PORT // 2]
        if far:
            chosen += rng.sample(far, k=min(LANES_PER_PORT - len(chosen), len(far)))
        for dest in chosen:
            km, straits = world.voyage(origin, dest)
            # The names as well as the count. A route that must avoid one named
            # strait cannot be chosen from a count, and `voyage` already knows
            # which ones it crossed. Comma-separated because an edge property
            # is a scalar; empty when the lane crosses none.
            link("CONNECTS_TO", origin["id"], dest["id"], distance_km=km,
                 transit_days=round(km / SEA_KM_PER_DAY, 2),
                 chokepoints=len(straits),
                 chokepoint_names=",".join(straits))


def disruptions(rng, world: World, make, link) -> list[dict]:
    """Scenario disruptions. Returns them in the form the shipments need."""
    events = []
    serial = 0

    def add(name, kind, scope, start, end, targets):
        nonlocal serial
        serial += 1
        built = make("Disruption", rid("disruption", serial, 4), name=name, kind=kind,
                     scope=scope, from_date=start.isoformat(),
                     to_date=end.isoformat() if end else None, ongoing=end is None,
                     severity=rng.choice(["amber", "amber", "red"]))
        for target in targets:
            link("AFFECTED", built["id"], target)
        events.append({"id": built["id"], "start": start, "end": end or AS_OF,
                       "targets": set(targets)})

    for scenario in CHOKEPOINT_SCENARIOS:
        add(scenario["name"], scenario["kind"], "chokepoint", scenario["start"],
            scenario["end"], [world.chokepoint[t]["id"] for t in scenario["targets"]])

    span = (AS_OF - WINDOW_START).days
    for _ in range(PORT_EVENTS):
        centre = weighted_pick(rng, world.ports, [world.weight(p) for p in world.ports])
        kind = rng.choice(PORT_EVENT_KINDS)
        start = WINDOW_START + timedelta(days=rng.randint(0, span - 30))
        end = start + timedelta(days=rng.randint(2, 21))
        reach = 0.0 if kind in ("strike", "congestion") else 250.0
        around = sorted(
            (haversine_km(centre["lat"], centre["lon"], p["lat"], p["lon"]), p["id"])
            for p in world.ports if p["id"] != centre["id"])
        hit = [centre["id"]] + [port_id for km, port_id in around if km <= reach][:5]
        add(f"Scenario: {kind} at {centre['name']}", kind, "port", start, end, hit)
    return events


def stocked(company, kind, supplies, makes, family_inputs, family_finished, rng):
    """Which products a facility of this kind, for this company, deals in."""
    if company["role"] == "supplier":
        return sorted(p for p, who in supplies.items() if company in who)
    if company["role"] == "manufacturer":
        fams = makes[company["id"]]
        if kind == "plant":
            return sorted(p for f in fams for p in family_finished[f])
        return sorted({p for f in fams for p in family_inputs[f]})
    finished = sorted(p for group in family_finished.values() for p in group)
    return sorted(rng.sample(finished, k=rng.randint(3, 8)))


def build_buyers(companies, makes, family_inputs, family_finished,
                 component_inputs, supplies) -> list[tuple[dict, str]]:
    """Every (buyer, product) pair a purchase order can be drawn from."""
    pairs: list[tuple[dict, str]] = []
    for company in companies["manufacturer"]:
        for fam in makes[company["id"]]:
            pairs += [(company, pid) for pid in family_inputs[fam]]
    for company in companies["supplier"]:
        for pid in sorted(p for p, who in supplies.items() if company in who):
            pairs += [(company, raw) for raw in component_inputs.get(pid, [])]
    finished = sorted(p for group in family_finished.values() for p in group)
    for role in ("distributor", "retailer"):
        for company in companies[role]:
            # A deterministic slice rather than a random sample, so the buyer
            # list does not depend on how many draws came before it.
            start = int(company["id"].split(":")[1]) % len(finished)
            pairs += [(company, finished[(start + i * 7) % len(finished)])
                      for i in range(5)]
    return pairs


class Tally:
    """Counts kept while shipments are built, written out as nodes and edges.

    Monthly chokepoint traffic, port calls and each country's dependence on a
    port are all COUNTED FROM THE SHIPMENTS rather than generated separately.
    A second, independent set of invented figures would disagree with the
    first, and a query joining the two would expose it.
    """

    def __init__(self):
        self.calls: Counter = Counter()
        self.transits: dict[tuple[str, str], list] = defaultdict(lambda: [0, 0, 0.0])
        self.imports: Counter = Counter()
        self.exports: Counter = Counter()

    def sea_shipment(self, shipment, carrier, origin, dest, straits, world,
                     supplier, buyer) -> None:
        self.calls[(carrier["id"], origin["id"])] += 1
        self.calls[(carrier["id"], dest["id"])] += 1
        month = shipment["depart_date"][:7]
        for strait in straits:
            entry = self.transits[(world.chokepoint[strait]["id"], month)]
            entry[0] += 1
            entry[1] += shipment["teu"]
            entry[2] += shipment["value_usd"]
        self.exports[(supplier["iso3"], origin["id"])] += shipment["value_usd"]
        self.imports[(buyer["iso3"], dest["id"])] += shipment["value_usd"]

    def write(self, world: World, make, link) -> None:
        for (carrier_id, port_id), count in sorted(self.calls.items()):
            link("CALLS_AT", carrier_id, port_id, calls=count)

        for (chokepoint_id, month), (count, teu, value) in sorted(self.transits.items()):
            node_id = f"transit:{chokepoint_id.split(':')[1]}:{month}"
            make("TransitMonth", node_id, chokepoint=world.by_id[chokepoint_id]["name"],
                 period=month, year=int(month[:4]), month=int(month[5:]),
                 shipments=count, teu=teu, value_usd=round(value, 2))
            link("OBSERVED_AT", node_id, chokepoint_id)

        pairs = sorted(set(self.imports) | set(self.exports))
        by_country: dict[str, list] = defaultdict(list)
        for iso3, port_id in pairs:
            bought = self.imports[(iso3, port_id)]
            sold = self.exports[(iso3, port_id)]
            by_country[iso3].append((bought + sold, port_id, bought, sold))
        for iso3, rows in sorted(by_country.items()):
            ranked = sorted(rows, key=lambda r: (-r[0], r[1]))[:DEPENDENCIES_PER_COUNTRY]
            for total, port_id, bought, sold in ranked:
                link("DEPENDS_ON", f"country:{iso3}", port_id, import_usd=round(bought),
                     export_usd=round(sold), trade_usd=round(total))


def build_shipment(rng, world, events, make, link, tally, carriers, facilities,
                   shipment_id, po, supplier, buyer, product, quantity, depart):
    weight_kg = round(quantity * product["unit_weight_kg"], 1)
    props = {"quantity": quantity, "weight_kg": weight_kg,
             "value_usd": round(quantity * po["unit_price_usd"], 2),
             "depart_date": depart.isoformat(), "rerouted": False, "delay_days": 0}
    straits: list[str] = []
    impacts: list[tuple[str, str]] = []
    origin = dest = None

    domestic = supplier["iso3"] == buyer["iso3"]
    by_air = (not domestic and product["air_eligible"] and rng.random() < 0.3
              and world.airports_in.get(supplier["iso3"])
              and world.airports_in.get(buyer["iso3"]))

    if domestic:
        props["mode"] = "road"
        props["distance_km"] = float(rng.randint(40, 1600))
        props["distance_basis"] = "invented"
        planned = max(1, round(props["distance_km"] / ROAD_KM_PER_DAY))
    elif by_air:
        origin = rng.choice(world.airports_in[supplier["iso3"]])
        dest = rng.choice(world.airports_in[buyer["iso3"]])
        props["mode"] = "air"
        props["distance_km"] = round(
            haversine_km(origin["lat"], origin["lon"], dest["lat"], dest["lon"]), 1)
        props["distance_basis"] = "great_circle"
        planned = rng.randint(2, 5)
    else:
        origin = pick_port(rng, world.gateways[supplier["iso3"]], None)
        dest = pick_port(rng, world.gateways[buyer["iso3"]], origin)
        props["mode"] = "sea"
        props["teu"] = max(1, round(weight_kg / 14000))
        props["distance_km"], straits = world.voyage(origin, dest)
        props["distance_basis"] = "measured_via_chokepoints"
        planned = (max(1, round(props["distance_km"] / SEA_KM_PER_DAY))
                   + PORT_HANDLING_DAYS)

    # The draw is made for every shipment, booked or not, so that moving AS_OF
    # changes which shipments have sailed without reshuffling the rest.
    delay = rng.choice([0, 0, 0, 0, 1, 1, 2, 3, 5])
    arrive_planned = depart + timedelta(days=planned)
    sailed = depart <= AS_OF
    if not sailed:
        delay = 0      # nothing has happened to a shipment that has not left

    if props["mode"] == "sea" and sailed:
        for event in events:
            if event["start"] > arrive_planned or event["end"] < depart:
                continue
            on_route = {world.chokepoint[s]["id"] for s in straits}
            hit_straits = event["targets"] & on_route
            hit_ports = event["targets"] & {origin["id"], dest["id"]}
            if hit_straits:
                names = {s for s in straits if world.chokepoint[s]["id"] in hit_straits}
                if names & DIVERTIBLE and not props["rerouted"] and rng.random() < 0.65:
                    detour_km, detour = world.voyage(origin, dest, frozenset(DIVERTIBLE))
                    extra_km = max(0.0, detour_km - props["distance_km"])
                    straits = detour
                    props["rerouted"] = True
                    props["distance_km"] = detour_km
                    delay += round(extra_km / SEA_KM_PER_DAY)
                    impacts.append((event["id"], "rerouted"))
                    continue
                delay += rng.randint(2, 12)
                impacts.append((event["id"], "delayed_at_chokepoint"))
            elif hit_ports:
                delay += rng.randint(2, 9)
                impacts.append((event["id"], "delayed_at_port"))

    arrive = arrive_planned + timedelta(days=delay)
    props["planned_transit_days"] = planned
    props["delay_days"] = delay
    props["planned_arrival"] = arrive_planned.isoformat()
    if not sailed:
        props["status"] = "booked"
    elif arrive > AS_OF:
        props["status"] = "in_transit"
    else:
        # Only a delivered shipment has an arrival to judge. `on_time` is left
        # off the others rather than guessed.
        props["status"] = "delivered"
        props["arrival_date"] = arrive.isoformat()
        props["actual_transit_days"] = planned + delay
        props["on_time"] = delay <= 2

    shipment = make("Shipment", shipment_id, shipment_no=shipment_id.split(":")[1], **props)
    link("FULFILS", shipment_id, po["id"])
    link("CONTAINS", shipment_id, product["id"], quantity=quantity)

    pool = carriers["ocean" if props["mode"] == "sea" else props["mode"]]
    carrier = rng.choice(pool)
    link("CARRIED_BY", shipment_id, carrier["id"])
    link("SHIPPED_FROM", shipment_id, rng.choice(facilities[supplier["id"]])["id"])
    link("DELIVERED_TO", shipment_id, rng.choice(facilities[buyer["id"]])["id"])
    if origin is not None:
        link("ORIGIN", shipment_id, origin["id"])
        link("DESTINATION", shipment_id, dest["id"])
    if props["mode"] == "sea" and sailed:
        # A booked shipment has not sailed, so it has crossed nothing yet.
        tally.sea_shipment(shipment, carrier, origin, dest, straits, world,
                           supplier, buyer)
    for sequence, strait in enumerate(straits, start=1):
        link("TRANSITS", shipment_id, world.chokepoint[strait]["id"], sequence=sequence)
    for event_id, effect in impacts:
        link("IMPACTED_BY", shipment_id, event_id, effect=effect)
    return shipment


def pick_port(rng, gateways: list[tuple[dict, float]], avoid: dict | None) -> dict:
    """A gateway port by weight, not the one the voyage starts from."""
    choices = [(p, w) for p, w in gateways if avoid is None or p["id"] != avoid["id"]]
    choices = choices or gateways
    return weighted_pick(rng, [p for p, _ in choices], [w for _, w in choices])
