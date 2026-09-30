"""MCP server exposing the supply chain and logistics KG.

    python -m mcp_server.server                       # embedded, quick subset
    python -m mcp_server.server --scale 1.0           # embedded, full graph
    SUPPLYCHAIN_KG_URL=http://127.0.0.1:8080 python -m mcp_server.server
    python -m mcp_server.server --list-tools

Each tool is one entry from `benchmarks/queries.py`, so the queries an agent can
run are exactly the ones that are checked against a reference answer
(`list_disruptions` is the one exception: a plain listing, written here). Adding a
tool means adding a catalog entry and its reference, not writing fresh Cypher
here where nothing would check it.

Every answer carries its `layer` and a plain statement of what that means. An
agent reading "order value caught in the Red Sea disruption" must be able to
tell, without being told, that the disruption is a scenario and the orders are
invented.
"""
from __future__ import annotations

import argparse
import os
import sys

from fastmcp import FastMCP

from benchmarks.queries import QUERIES, get, render
from etl import generate as gen
from etl import loader

URL_ENV = "SUPPLYCHAIN_KG_URL"
GRAPH_ENV = "SUPPLYCHAIN_KG_GRAPH"
# The embedded engine loads at start-up. A fifth of the generated layer keeps
# that to about a minute; the real layer is always loaded in full.
DEFAULT_SCALE = 0.2

LAYER_NOTE = {
    "real": ("Public data only: places, classifications and World Bank scores. "
             "This is a statement about the world."),
    "synthetic": ("GENERATED data only. Companies, products, orders, shipments "
                  "and disruptions are invented; names are coined and "
                  "disruptions are scenarios. This shows the question being "
                  "answered; the numbers describe nothing real."),
    "both": ("REAL places joined to GENERATED traffic, events or orders. The "
             "port, chokepoint or country exists; what passed through it, and "
             "what happened there, is invented."),
}

mcp = FastMCP("supplychain-logistics-kg")
_client = None
_settings = {"url": os.environ.get(URL_ENV), "scale": DEFAULT_SCALE,
             "seed": gen.DEFAULT_SEED,
             "graph": os.environ.get(GRAPH_ENV, loader.GRAPH)}


def graph_name() -> str:
    """The graph to query. The embedded engine always uses the default one."""
    return _settings["graph"] if _settings["url"] else loader.GRAPH


def client():
    """Connect on first use, so `--list-tools` needs no engine and no data."""
    global _client
    if _client is None:
        if _settings["url"]:
            _client = loader.connect(_settings["url"])
        else:
            _client, _, _ = loader.load_embedded(
                "all", _settings["seed"], _settings["scale"],
                log=lambda msg: print(msg, file=sys.stderr))
    return _client


def answer(query_id: str, **params) -> dict:
    entry = get(query_id)
    given = {k: v for k, v in params.items() if v is not None}
    result = client().query(render(entry, **given), graph_name())
    return {
        "id": entry["id"],
        "question": entry["question"],
        "parameters": {**entry["params"], **given},
        "columns": result.columns,
        "rows": result.records,
        "layer": entry["layer"],
        "how_to_read_this": LAYER_NOTE[entry["layer"]],
    }


@mcp.tool()
def list_questions() -> list[dict]:
    """Every question this graph can answer, and what each answer rests on."""
    return [{"id": q["id"], "title": q["title"], "question": q["question"],
             "layer": q["layer"], "parameters": q["params"],
             "why_graph": q["why_graph"]} for q in QUERIES]


@mcp.tool()
def chokepoint_traffic(from_period: str = "2024-01", to_period: str = "2024-12") -> dict:
    """Generated shipments per month through the Suez Canal and round the Cape
    of Good Hope. Periods are YYYY-MM."""
    return answer("SC01", from_period=from_period, to_period=to_period)


@mcp.tool()
def most_depended_on_ports(limit: int = 10) -> dict:
    """The ports the most economies depend on, counted from generated shipments."""
    return answer("SC02", limit=limit)


@mcp.tool()
def ports_an_economy_depends_on(iso3: str = "AUT", limit: int = 8) -> dict:
    """The ports an economy's generated trade moves through, by ISO 3166 alpha-3
    code. Most telling for a landlocked economy."""
    return answer("SC03", iso3=iso3.upper(), limit=limit)


@mcp.tool()
def sea_lanes_from_port(port: str = "Singapore", limit: int = 8) -> dict:
    """A port's longest sea lanes. The ports are real and the distance is
    measured between them; that a service runs on the lane is assumed."""
    return answer("SC04", port=port, limit=limit)


@mcp.tool()
def value_through_chokepoints() -> dict:
    """Shipment value passing through each chokepoint."""
    return answer("SC05")


@mcp.tool()
def buyers_hit_by_disruption(disruption: str = "Scenario: Red Sea route disrupted",
                             limit: int = 10) -> dict:
    """The buyers with the most order value caught in a disruption. The name
    must match a Disruption exactly; see `list_disruptions`."""
    return answer("SC06", disruption=disruption, limit=limit)


@mcp.tool()
def reroute_versus_delay(min_shipments: int = 20) -> dict:
    """Per disruption: shipments rerouted against shipments held, and the delay."""
    return answer("SC07", min_shipments=min_shipments)


@mcp.tool()
def goods_depending_on_material(material: str = "Lithium carbonate") -> dict:
    """Finished goods that depend on a raw material at any depth of the bill of
    materials."""
    return answer("SC08", material=material)


@mcp.tool()
def narrowest_supply_base(limit: int = 10) -> dict:
    """Products that can be sourced from the fewest countries."""
    return answer("SC09", limit=limit)


@mcp.tool()
def stock_at_risk_behind_ports(kind: str = "storm", limit: int = 10) -> dict:
    """Products below safety stock behind ports hit by a kind of scenario event:
    storm, strike, flood, congestion or earthquake."""
    return answer("SC10", kind=kind.lower(), limit=limit)


@mcp.tool()
def carrier_on_time(min_shipments: int = 200, limit: int = 10) -> dict:
    """Ocean carriers ranked by on-time delivery."""
    return answer("SC11", min_shipments=min_shipments, limit=limit)


@mcp.tool()
def suppliers_in_weak_logistics_economies(max_lpi: float = 2.6, limit: int = 10) -> dict:
    """Suppliers based where the World Bank Logistics Performance Index is at or
    below a score (1 low to 5 high)."""
    return answer("SC12", max_lpi=float(max_lpi), limit=limit)


@mcp.tool()
def exposure_to_ongoing_disruptions(limit: int = 10) -> dict:
    """Shipments at sea routed through a chokepoint with a disruption in force."""
    return answer("SC13", limit=limit)


@mcp.tool()
def provenance_split() -> dict:
    """How much of this graph is real and how much is generated."""
    return answer("SC14")


@mcp.tool()
def logistics_performance_by_economy(limit: int = 10) -> dict:
    """Economies ranked by the World Bank Logistics Performance Index, with
    their ports and large airports. Real data."""
    return answer("SC15", limit=limit)


@mcp.tool()
def product_classification(limit: int = 8) -> dict:
    """Harmonized System chapters per section of traded goods. Real data."""
    return answer("SC16", limit=limit)


@mcp.tool()
def list_disruptions(scope: str = "chokepoint") -> dict:
    """Scenario disruptions, newest first, with their exact names. scope is
    `chokepoint` or `port`. Every one is generated; none records a real event."""
    from etl.helpers import cypher_literal
    result = client().query(
        "MATCH (d:Disruption) WHERE d.scope = "
        f"{cypher_literal(scope.lower())} "
        "WITH d.name AS name, d.kind AS kind, d.from_date AS from_date, "
        "d.ongoing AS ongoing "
        "RETURN name, kind, from_date, ongoing ORDER BY from_date DESC",
        graph_name())
    return {"columns": result.columns, "rows": result.records, "layer": "synthetic",
            "how_to_read_this": LAYER_NOTE["synthetic"]}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="supplychain-logistics-kg-mcp")
    parser.add_argument("--url", default=os.environ.get(URL_ENV),
                        help=f"A running Samyama server. Also read from ${URL_ENV}.")
    parser.add_argument("--graph", default=os.environ.get(GRAPH_ENV, loader.GRAPH),
                        help=f"Graph, or tenant, on the server. Also ${GRAPH_ENV}.")
    parser.add_argument("--scale", type=float, default=DEFAULT_SCALE,
                        help="Size of the generated layer in embedded mode.")
    parser.add_argument("--seed", type=int, default=gen.DEFAULT_SEED)
    parser.add_argument("--list-tools", action="store_true",
                        help="Print the tools and exit. Needs no engine.")
    args = parser.parse_args(argv)
    _settings.update(url=args.url, scale=args.scale, seed=args.seed, graph=args.graph)

    if args.list_tools:
        import asyncio
        tools = asyncio.run(mcp.list_tools())
        print(f"supplychain-logistics-kg: {len(tools)} tools\n")
        for tool in tools:
            first_line = (tool.description or "").strip().splitlines()[0]
            print(f"  {tool.name:40} {first_line}")
        return

    client()            # load before serving, so the first call is not the slow one
    mcp.run()


if __name__ == "__main__":
    main()
