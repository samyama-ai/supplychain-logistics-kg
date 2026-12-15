"""Every catalog query, written a second time in plain Python.

Why this exists: Samyama v1.7.0 returned wrong answers without raising -- rows
in no order, joins not enforced, rows quietly dropped (see
docs/engine-notes.md). None of that was reproduced on 1.9.0, but a query that
runs still proves nothing about whether its answer is right. So each query in
`benchmarks/queries.py` has a reference here that computes the same answer from
the node and edge lists the loader sent, with no Cypher and no engine, and
`check()` compares the two.

The references are deliberately dull: loops and dictionaries, written from the
question and not from the Cypher, so that a mistake in one is unlikely to be
repeated in the other.
"""
from __future__ import annotations

import math
from collections import defaultdict


def rounded(value: float) -> int:
    """Round half away from zero, as the engine's `round()` does.

    Python's own `round` sends 2.5 to 2.
    """
    return int(math.floor(abs(value) + 0.5)) * (1 if value >= 0 else -1)


class Graph:
    def __init__(self, nodes: list[dict], edges: list[dict]):
        self.node = {n["id"]: n for n in nodes}
        self.by_label: dict[str, list[dict]] = defaultdict(list)
        for n in nodes:
            self.by_label[n["_label"]].append(n)
        self.by_type: dict[str, list[dict]] = defaultdict(list)
        self.out: dict[tuple[str, str], list[dict]] = defaultdict(list)
        for e in edges:
            self.by_type[e["_type"]].append(e)
            self.out[(e["_type"], e["src"])].append(e)

    def pairs(self, edge_type: str):
        """(edge, source node, target node) for every edge of a type."""
        for e in self.by_type[edge_type]:
            yield e, self.node[e["src"]], self.node[e["dst"]]

    def target(self, edge_type: str, src_id: str) -> dict:
        (found,) = self.out[(edge_type, src_id)]
        return self.node[found["dst"]]


# Each reference returns (rows, keys): every row the query could return, with
# no LIMIT applied, and beside each row the tuple it sorts on, ascending.

def sc01(g: Graph, from_period, to_period):
    months: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for _, month, place in g.pairs("OBSERVED_AT"):
        if not from_period <= month["period"] <= to_period:
            continue
        if place["name"] == "Suez Canal":
            months[month["period"]][0] += month["shipments"]
        elif place["name"] == "Cape of Good Hope":
            months[month["period"]][1] += month["shipments"]
    rows = [[period, suez, cape] for period, (suez, cape) in months.items()]
    return rows, [(r[0],) for r in rows]


def sc02(g: Graph, limit):
    economies: dict[str, int] = defaultdict(int)
    usd: dict[str, float] = defaultdict(float)
    for e, _, port in g.pairs("DEPENDS_ON"):
        economies[port["id"]] += 1
        usd[port["id"]] += e["trade_usd"]
    rows = []
    for port_id, count in economies.items():
        home = g.target("LOCATED_IN", port_id)
        rows.append([g.node[port_id]["name"], home["name"], count,
                     rounded(usd[port_id] / 1000000.0)])
    return rows, [(-r[2], -r[3], r[0]) for r in rows]


def sc03(g: Graph, iso3, limit):
    rows, keys = [], []
    for e, country, port in g.pairs("DEPENDS_ON"):
        if country["iso3"] != iso3:
            continue
        home = g.target("LOCATED_IN", port["id"])
        rows.append([port["name"], home["name"], rounded(e["import_usd"] / 1000000.0),
                     rounded(e["export_usd"] / 1000000.0)])
        keys.append((-e["trade_usd"], port["name"]))
    return rows, keys


def sc04(g: Graph, port, limit):
    rows = []
    for e, origin, dest in g.pairs("CONNECTS_TO"):
        if origin["name"] != port:
            continue
        home = g.target("LOCATED_IN", dest["id"])
        rows.append([dest["name"], home["name"], e["distance_km"], e["transit_days"],
                     e["chokepoints"]])
    return rows, [(-r[2], r[0]) for r in rows]


def sc05(g: Graph):
    count: dict[str, int] = defaultdict(int)
    value: dict[str, float] = defaultdict(float)
    for _, shipment, place in g.pairs("TRANSITS"):
        count[place["name"]] += 1
        value[place["name"]] += shipment["value_usd"]
    rows = [[name, count[name], rounded(value[name] / 1000000.0)] for name in count]
    return rows, [(-r[2], r[0]) for r in rows]


def sc06(g: Graph, disruption, limit):
    stats: dict[str, list] = defaultdict(lambda: [0, 0.0, 0])
    for _, shipment, event in g.pairs("IMPACTED_BY"):
        if event["name"] != disruption:
            continue
        order = g.target("FULFILS", shipment["id"])
        buyer = g.target("PLACED_BY", order["id"])
        entry = stats[buyer["id"]]
        entry[0] += 1
        entry[1] += shipment["value_usd"]
        entry[2] += shipment["delay_days"]
    rows = []
    for buyer_id, (n, value, delay) in stats.items():
        buyer = g.node[buyer_id]
        rows.append([buyer["name"], buyer["iso3"], n, rounded(value / 1000000.0),
                     rounded(delay / n)])
    return rows, [(-r[3], r[0]) for r in rows]


def sc07(g: Graph, min_shipments):
    stats: dict[tuple, list] = defaultdict(lambda: [0, 0])
    for e, shipment, event in g.pairs("IMPACTED_BY"):
        entry = stats[(event["name"], e["effect"])]
        entry[0] += 1
        entry[1] += shipment["delay_days"]
    rows = [[name, effect, n, rounded(delay / n)]
            for (name, effect), (n, delay) in stats.items() if n >= min_shipments]
    return rows, [(-r[2], r[0]) for r in rows]


def sc08(g: Graph, material):
    parents: dict[str, list[str]] = defaultdict(list)
    for e in g.by_type["COMPONENT_OF"]:
        parents[e["src"]].append(e["dst"])
    found: set[str] = set()
    frontier = {p["id"] for p in g.by_label["Product"] if p["name"] == material}
    for _ in range(4):
        frontier = {up for node_id in frontier for up in parents[node_id]}
        found |= frontier
    rows = [[g.node[i]["name"], g.node[i]["family"], g.node[i]["unit_cost_usd"]]
            for i in found if g.node[i]["kind"] == "finished_good"]
    return rows, [(r[0],) for r in rows]


def sc09(g: Graph, limit):
    who: dict[str, list[dict]] = defaultdict(list)
    for _, company, product in g.pairs("SUPPLIES"):
        who[product["id"]].append(company)
    rows = []
    for product_id, companies in who.items():
        product = g.node[product_id]
        rows.append([product["name"], product["kind"], len(companies),
                     len({c["iso3"] for c in companies})])
    return rows, [(r[3], r[2], r[0]) for r in rows]


def sc10(g: Graph, kind, limit):
    hit: dict[str, set] = defaultdict(set)
    for _, event, place in g.pairs("AFFECTED"):
        if event["kind"] == kind and place["_label"] == "Port":
            hit[place["id"]].add(event["id"])
    low: dict[str, set] = defaultdict(set)
    for e, facility, product in g.pairs("STOCKS"):
        if e["on_hand"] < e["safety_stock"]:
            low[facility["id"]].add(product["id"])
    facilities: dict[str, set] = defaultdict(set)
    products: dict[str, set] = defaultdict(set)
    for _, facility, port in g.pairs("SERVED_BY"):
        if port["id"] in hit and low[facility["id"]]:
            facilities[port["id"]].add(facility["id"])
            products[port["id"]] |= low[facility["id"]]
    rows = [[g.node[p]["name"], len(hit[p]), len(facilities[p]), len(products[p])]
            for p in facilities]
    return rows, [(-r[3], -r[1], r[0]) for r in rows]


def sc11(g: Graph, min_shipments, limit):
    stats: dict[str, list] = defaultdict(lambda: [0, 0])
    for _, shipment, carrier in g.pairs("CARRIED_BY"):
        if shipment["status"] == "delivered" and shipment["mode"] == "sea":
            stats[carrier["name"]][0] += 1
            stats[carrier["name"]][1] += 1 if shipment["on_time"] else 0
    rows = [[name, n, rounded(100.0 * good / n)]
            for name, (n, good) in stats.items() if n >= min_shipments]
    return rows, [(-r[2], r[0]) for r in rows]


def sc12(g: Graph, max_lpi, limit):
    count: dict[str, int] = defaultdict(int)
    for _, company, country in g.pairs("BASED_IN"):
        if (company["_label"] == "Company" and company["role"] == "supplier"
                and country.get("lpi_overall") is not None
                and country["lpi_overall"] <= max_lpi):
            count[country["id"]] += 1
    rows = [[g.node[c]["name"], g.node[c]["lpi_overall"], g.node[c]["lpi_overall_year"], n]
            for c, n in count.items()]
    return rows, [(-r[3], r[0]) for r in rows]


def sc13(g: Graph, limit):
    ongoing: dict[str, list[dict]] = defaultdict(list)
    for _, event, place in g.pairs("AFFECTED"):
        if event["ongoing"] and place["_label"] == "Chokepoint":
            ongoing[place["id"]].append(event)
    stats: dict[tuple, list] = defaultdict(lambda: [0, 0.0])
    for _, shipment, place in g.pairs("TRANSITS"):
        if shipment["status"] != "in_transit":
            continue
        for event in ongoing[place["id"]]:
            entry = stats[(event["name"], place["name"])]
            entry[0] += 1
            entry[1] += shipment["value_usd"]
    rows = [[name, place, n, rounded(value / 1000000.0)]
            for (name, place), (n, value) in stats.items()]
    return rows, [(-r[3], r[1]) for r in rows]


def sc14(g: Graph):
    count: dict[str, int] = defaultdict(int)
    for n in g.node.values():
        count[n["provenance"]] += 1
    rows = [[kind, n] for kind, n in count.items()]
    return rows, [(-r[1],) for r in rows]


def sc15(g: Graph, limit):
    ports: dict[str, int] = defaultdict(int)
    airports: dict[str, int] = defaultdict(int)
    for _, place, country in g.pairs("LOCATED_IN"):
        if place["_label"] == "Port":
            ports[country["id"]] += 1
        elif place["_label"] == "Airport":
            airports[country["id"]] += 1
    rows = []
    for country_id in ports:
        country = g.node[country_id]
        # The query is an inner join: an economy needs a score, a port AND an
        # airport to appear. One with ports and no large airport is left out.
        if country.get("lpi_overall") is None or not airports[country_id]:
            continue
        rows.append([country["name"], country["lpi_overall"], country["lpi_overall_year"],
                     ports[country_id], airports[country_id]])
    return rows, [(-r[1], r[0]) for r in rows]


def sc16(g: Graph, limit):
    chapters: dict[str, int] = defaultdict(int)
    for _, _, industry in g.pairs("PART_OF"):
        chapters[industry["id"]] += 1
    rows = [[g.node[i]["hs_section"], g.node[i]["name"], n] for i, n in chapters.items()]
    return rows, [(-r[2], r[0]) for r in rows]


def _disrupted_places(g: Graph) -> set:
    """Every port or chokepoint id some disruption hit."""
    return {e["dst"] for e in g.by_type["AFFECTED"]}


def _facilities_per_port(g: Graph) -> dict:
    counts: dict[str, int] = defaultdict(int)
    for e in g.by_type["SERVED_BY"]:
        counts[e["dst"]] += 1
    return counts


def sc17(g: Graph, port, limit):
    disrupted = _disrupted_places(g)
    facilities = _facilities_per_port(g)
    rows, keys = [], []
    for lane, origin, alt in g.pairs("CONNECTS_TO"):
        if origin["name"] != port or alt["id"] in disrupted:
            continue
        rows.append([alt["name"], alt["iso3"], lane["distance_km"],
                     lane["transit_days"], facilities[alt["id"]]])
        keys.append((lane["distance_km"], alt["name"]))
    order = sorted(range(len(rows)), key=lambda i: keys[i])
    return [rows[i] for i in order], [keys[i] for i in order]


def _lanes_by_source(g: Graph) -> dict:
    """Outgoing sea lanes, as {port id: [(edge, destination id)]}."""
    out: dict[str, list] = defaultdict(list)
    for e in g.by_type["CONNECTS_TO"]:
        out[e["src"]].append((e, e["dst"]))
    return out


def _crosses(lane: dict, chokepoint: str) -> bool:
    return chokepoint in (lane.get("chokepoint_names") or "")


def _ways_round(g: Graph, lanes, origin_id, dest_id, chokepoint):
    """Every one-stop route from origin to destination clear of the strait.

    Returns the total distance of each, so a caller can count them or take
    the shortest.
    """
    found = []
    for first, via_id in lanes[origin_id]:
        if _crosses(first, chokepoint):
            continue
        for second, end_id in lanes[via_id]:
            if end_id != dest_id or _crosses(second, chokepoint):
                continue
            found.append(first["distance_km"] + second["distance_km"])
    return found


def sc18(g: Graph, chokepoint, limit):
    lanes = _lanes_by_source(g)
    rows, keys = [], []
    for lane, origin, dest in g.pairs("CONNECTS_TO"):
        if not _crosses(lane, chokepoint):
            continue
        n = len(_ways_round(g, lanes, origin["id"], dest["id"], chokepoint))
        rows.append([origin["name"], dest["name"], lane["distance_km"], n])
        keys.append((n, -lane["distance_km"], origin["name"], dest["name"]))
    order = sorted(range(len(rows)), key=lambda i: keys[i])
    return [rows[i] for i in order], [keys[i] for i in order]


def sc19(g: Graph, chokepoint, limit):
    lanes = _lanes_by_source(g)
    rows, keys = [], []
    for lane, origin, dest in g.pairs("CONNECTS_TO"):
        if not _crosses(lane, chokepoint):
            continue
        round_about = _ways_round(g, lanes, origin["id"], dest["id"], chokepoint)
        if not round_about:
            continue
        detour = min(round_about)
        extra = rounded(detour - lane["distance_km"])
        rows.append([origin["name"], dest["name"], lane["distance_km"],
                     detour, extra])
        keys.append((-extra, origin["name"], dest["name"]))
    order = sorted(range(len(rows)), key=lambda i: keys[i])
    return [rows[i] for i in order], [keys[i] for i in order]


REFERENCES = {
    "SC01": sc01, "SC02": sc02, "SC03": sc03, "SC04": sc04, "SC05": sc05,
    "SC06": sc06, "SC07": sc07, "SC08": sc08, "SC09": sc09, "SC10": sc10,
    "SC11": sc11, "SC12": sc12, "SC13": sc13, "SC14": sc14, "SC15": sc15,
    "SC16": sc16, "SC17": sc17, "SC18": sc18, "SC19": sc19,
}


def same(a, b) -> bool:
    if isinstance(a, float) or isinstance(b, float):
        return (a is not None and b is not None
                and math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-6))
    return a == b


def same_row(a, b) -> bool:
    return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b, strict=True))


def check(entry: dict, got: list[list], graph: Graph, **overrides) -> list[str]:
    """What is wrong with the engine's answer. An empty list means nothing.

    Four things are checked, because the engine can fail each on its own:
    the row count, that every row is one the reference also produced, that
    the rows are in the promised order, and -- under a LIMIT -- that they are
    the TOP rows and not just any correct ones.

    Ties are allowed for: rows that sort equal may come back in either order,
    and a LIMIT may cut through a tie at either row.
    """
    params = {**entry["params"], **overrides}
    rows, keys = REFERENCES[entry["id"]](graph, **params)
    limit = params.get("limit")
    want = len(rows) if limit is None else min(limit, len(rows))
    problems = []

    if len(got) != want:
        problems.append(f"{entry['id']}: {len(got)} rows, expected {want}")

    got_keys = []
    pool = list(zip(rows, keys, strict=True))
    for row in got:
        match = next((i for i, (r, _) in enumerate(pool) if same_row(r, row)), None)
        if match is None:
            problems.append(f"{entry['id']}: row not in the reference answer: {row}")
            continue
        got_keys.append(pool.pop(match)[1])      # each reference row used once

    if got_keys != sorted(got_keys):
        problems.append(f"{entry['id']}: rows are not in the promised order")
    if sorted(got_keys) != sorted(keys)[:len(got_keys)]:
        problems.append(f"{entry['id']}: rows are correct but are not the top "
                        f"{len(got_keys)} by the sort key")
    return problems
