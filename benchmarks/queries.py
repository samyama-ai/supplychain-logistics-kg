"""Query catalog for the supply chain and logistics knowledge graph.

Each entry is a question somebody running a supply chain actually asks. The
`why_graph` field records why it is awkward in a relational store -- most walk
from an event, through the network, to the orders and stock it puts at risk.

`layer` says what the answer rests on, and it matters how the answer is read:

  real       public data only. The answer is a statement about the world.
  synthetic  generated data only. The answer shows the question being
             answered; its numbers describe nothing real.
  both       real places, joined to generated traffic, events or orders. The
             port exists; what passed through it is invented.

Only two questions are `real`. The public sources free of restrictions on use
supply places and classifications, not traffic or events.

Written defensively, in the style Samyama v1.7.0 required. The engine used here
(1.9.0) no longer needs any of it -- docs/engine-notes.md records the tests --
but the style costs nothing and keeps the catalog runnable on an older server:
  * String literals are double-quoted.
  * Every query projects through a `WITH` and sorts on an alias that `WITH`
    established, never on one introduced in the `RETURN` that sorts on it.
  * A second MATCH leads with the variable it shares with the first.

`params` holds the defaults for the `$name` placeholders in `cypher`. They are
substituted by `render()` as escaped literals, never pasted in as text.
"""
from __future__ import annotations

import re

from etl.helpers import cypher_literal

QUERIES: list[dict] = [
    {
        "id": "SC01",
        "title": "What a chokepoint disruption does to traffic",
        "layer": "both",
        "question": ("Month by month, how many of our shipments went through the "
                     "Suez Canal and how many went round the Cape of Good Hope?"),
        "why_graph": ("Two series for two places, lined up on the same months. "
                      "Here each month is a node hanging off its chokepoint, so "
                      "the comparison is one pattern and one aggregation."),
        "params": {"from_period": "2024-01", "to_period": "2024-12"},
        "cypher": """
MATCH (t:TransitMonth)-[:OBSERVED_AT]->(c:Chokepoint)
WHERE t.period >= $from_period AND t.period <= $to_period
  AND (c.name = "Suez Canal" OR c.name = "Cape of Good Hope")
WITH t.period AS month,
     sum(CASE WHEN c.name = "Suez Canal" THEN t.shipments ELSE 0 END) AS via_suez,
     sum(CASE WHEN c.name = "Cape of Good Hope" THEN t.shipments ELSE 0 END) AS via_cape
RETURN month, via_suez, via_cape
ORDER BY month
""",
    },
    {
        "id": "SC02",
        "title": "Which ports the network leans on",
        "layer": "both",
        "question": ("Which ports do the most economies depend on for their trade, "
                     "and how much value moves through each?"),
        "why_graph": ("A port matters by how many economies route through it, not "
                      "by its own size. That is a count over incoming edges from "
                      "countries that are mostly not the port's own."),
        "params": {"limit": 10},
        "cypher": """
MATCH (c:Country)-[d:DEPENDS_ON]->(p:Port)
WITH p, count(c) AS economies, sum(d.trade_usd) AS usd
MATCH (p)-[:LOCATED_IN]->(home:Country)
WITH p.name AS port, home.name AS country, economies,
     round(usd / 1000000.0) AS trade_usd_million
RETURN port, country, economies, trade_usd_million
ORDER BY economies DESC, trade_usd_million DESC, port
LIMIT $limit
""",
    },
    {
        "id": "SC03",
        "title": "Where a landlocked economy's trade goes",
        "layer": "both",
        "question": ("This economy has no seaport of its own. Through which "
                     "foreign ports does its generated trade move?"),
        "why_graph": ("The answer lives in other countries' ports. It is a hop "
                      "from the economy to a port and a second hop to the country "
                      "that port belongs to."),
        "params": {"iso3": "AUT", "limit": 8},
        "cypher": """
MATCH (c:Country)-[d:DEPENDS_ON]->(p:Port)
WHERE c.iso3 = $iso3
MATCH (p)-[:LOCATED_IN]->(home:Country)
WITH p.name AS port, home.name AS port_country,
     round(d.import_usd / 1000000.0) AS imports_usd_million,
     round(d.export_usd / 1000000.0) AS exports_usd_million,
     d.trade_usd AS trade
RETURN port, port_country, imports_usd_million, exports_usd_million
ORDER BY trade DESC, port
LIMIT $limit
""",
    },
    {
        "id": "SC04",
        "title": "The longest sea lanes out of a port",
        "layer": "both",
        "question": ("Where do this port's longest sea lanes lead, how far is each, "
                     "and how many chokepoints does it cross?"),
        "why_graph": ("A lane is an edge with its own distance and transit time. "
                      "The same pattern, repeated, plans a multi-leg route."),
        "params": {"port": "Singapore", "limit": 8},
        "cypher": """
MATCH (a:Port)-[l:CONNECTS_TO]->(b:Port)
WHERE a.name = $port
MATCH (b)-[:LOCATED_IN]->(k:Country)
WITH b.name AS to_port, k.name AS country, l.distance_km AS distance_km,
     l.transit_days AS transit_days, l.chokepoints AS chokepoints
RETURN to_port, country, distance_km, transit_days, chokepoints
ORDER BY distance_km DESC, to_port
LIMIT $limit
""",
    },
    {
        "id": "SC05",
        "title": "Value at sea through each chokepoint",
        "layer": "both",
        "question": ("How much of our shipped value passes through each of the "
                     "world's chokepoints?"),
        "why_graph": ("A shipment crosses several chokepoints and a chokepoint "
                      "carries many shipments. Many-to-many, summed from one side."),
        "params": {},
        "cypher": """
MATCH (s:Shipment)-[:TRANSITS]->(c:Chokepoint)
WITH c.name AS chokepoint, count(s) AS shipments,
     round(sum(s.value_usd) / 1000000.0) AS value_usd_million
RETURN chokepoint, shipments, value_usd_million
ORDER BY value_usd_million DESC, chokepoint
""",
    },
    {
        "id": "SC06",
        "title": "Who a disruption hurt",
        "layer": "synthetic",
        "question": ("Which buyers had the most order value caught up in this "
                     "disruption, and how late did it arrive?"),
        "why_graph": ("Four hops from the event to the company: disruption, "
                      "shipment, purchase order, buyer. In SQL that is four joins "
                      "written out by hand; here it is the path."),
        "params": {"disruption": "Scenario: Red Sea route disrupted", "limit": 10},
        "cypher": """
MATCH (d:Disruption)<-[:IMPACTED_BY]-(s:Shipment)-[:FULFILS]->(o:PurchaseOrder),
      (o)-[:PLACED_BY]->(b:Company)
WHERE d.name = $disruption
WITH b.name AS buyer, b.iso3 AS country, count(s) AS shipments,
     round(sum(s.value_usd) / 1000000.0) AS value_usd_million,
     round(avg(s.delay_days)) AS avg_delay_days
RETURN buyer, country, shipments, value_usd_million, avg_delay_days
ORDER BY value_usd_million DESC, buyer
LIMIT $limit
""",
    },
    {
        "id": "SC07",
        "title": "What rerouting costs against waiting",
        "layer": "synthetic",
        "question": ("For each disruption, how many shipments were rerouted, how "
                     "many were held up, and what delay did each group take?"),
        "why_graph": ("The effect is a property of the edge between a shipment "
                      "and an event, not of either one. A shipment hit by two "
                      "events carries two effects."),
        "params": {"min_shipments": 20},
        "cypher": """
MATCH (s:Shipment)-[i:IMPACTED_BY]->(d:Disruption)
WITH d.name AS disruption, i.effect AS effect, count(s) AS shipments,
     round(avg(s.delay_days)) AS avg_delay_days
WHERE shipments >= $min_shipments
RETURN disruption, effect, shipments, avg_delay_days
ORDER BY shipments DESC, disruption
""",
    },
    {
        "id": "SC08",
        "title": "Finished goods that hang on one raw material",
        "layer": "synthetic",
        "question": ("Which finished goods ultimately depend on this raw material, "
                     "however many steps down the bill of materials it sits?"),
        "why_graph": ("The depth is not known in advance. A variable-length path "
                      "walks the bill of materials to whatever depth it has; SQL "
                      "needs a recursive query per product."),
        "params": {"material": "Lithium carbonate"},
        "cypher": """
MATCH (raw:Product)-[:COMPONENT_OF*1..4]->(f:Product)
WHERE raw.name = $material AND f.kind = "finished_good"
WITH DISTINCT f.name AS finished_good, f.family AS family, f.unit_cost_usd AS unit_cost_usd
RETURN finished_good, family, unit_cost_usd
ORDER BY finished_good
""",
    },
    {
        "id": "SC09",
        "title": "Products with the narrowest supply base",
        "layer": "synthetic",
        "question": ("Which products can be sourced from the fewest countries, "
                     "and from how few suppliers?"),
        "why_graph": ("Concentration is a property of the set of suppliers, not "
                      "of any one of them."),
        "params": {"limit": 10},
        "cypher": """
MATCH (c:Company)-[:SUPPLIES]->(p:Product)
WITH p.name AS product, p.kind AS kind, count(c) AS suppliers,
     count(DISTINCT c.iso3) AS countries
RETURN product, kind, suppliers, countries
ORDER BY countries, suppliers, product
LIMIT $limit
""",
    },
    {
        "id": "SC10",
        "title": "Stock at risk behind a disrupted port",
        "layer": "both",
        "question": ("Behind the ports this kind of event has hit, which products "
                     "are already below their safety stock?"),
        "why_graph": ("From an event to a port, to the facilities that port "
                      "serves, to what they hold. The risk is in the combination, "
                      "and no single table has it."),
        "params": {"kind": "storm", "limit": 10},
        "cypher": """
MATCH (d:Disruption)-[:AFFECTED]->(p:Port)<-[:SERVED_BY]-(f:Facility)-[st:STOCKS]->(pr:Product)
WHERE d.kind = $kind AND st.on_hand < st.safety_stock
WITH p.name AS port, count(DISTINCT d) AS events, count(DISTINCT f) AS facilities,
     count(DISTINCT pr) AS products_below_safety
RETURN port, events, facilities, products_below_safety
ORDER BY products_below_safety DESC, events DESC, port
LIMIT $limit
""",
    },
    {
        "id": "SC11",
        "title": "Carrier on-time performance",
        "layer": "synthetic",
        "question": "Which ocean carriers deliver on time most often?",
        "why_graph": ("Simple on its own. It earns its place by being joinable "
                      "to everything else: the same carrier, by lane, by "
                      "chokepoint, by disruption."),
        "params": {"min_shipments": 200, "limit": 10},
        "cypher": """
MATCH (s:Shipment)-[:CARRIED_BY]->(c:Carrier)
WHERE s.status = "delivered" AND s.mode = "sea"
WITH c.name AS carrier, count(s) AS delivered,
     sum(CASE WHEN s.on_time THEN 1 ELSE 0 END) AS on_time
WHERE delivered >= $min_shipments
WITH carrier, delivered, round(100.0 * on_time / delivered) AS on_time_pct
RETURN carrier, delivered, on_time_pct
ORDER BY on_time_pct DESC, carrier
LIMIT $limit
""",
    },
    {
        "id": "SC12",
        "title": "Suppliers in economies with weak logistics",
        "layer": "both",
        "question": ("How many of our suppliers sit in economies that score "
                     "poorly on the World Bank's Logistics Performance Index?"),
        "why_graph": ("A real score on the country, a generated supplier in it. "
                      "One hop joins an external risk measure to the supply base."),
        "params": {"max_lpi": 2.6, "limit": 10},
        "cypher": """
MATCH (c:Company)-[:BASED_IN]->(k:Country)
WHERE c.role = "supplier" AND k.lpi_overall <= $max_lpi
WITH k.name AS country, k.lpi_overall AS lpi_overall, k.lpi_overall_year AS lpi_year,
     count(c) AS suppliers
RETURN country, lpi_overall, lpi_year, suppliers
ORDER BY suppliers DESC, country
LIMIT $limit
""",
    },
    {
        "id": "SC13",
        "title": "Open orders exposed to a disruption still in force",
        "layer": "both",
        "question": ("Which shipments still at sea are routed through a chokepoint "
                     "that has a disruption in force right now?"),
        "why_graph": ("Live exposure is the intersection of three things: what is "
                      "in transit, what it passes through, and what is currently "
                      "disrupted."),
        "params": {"limit": 10},
        "cypher": """
MATCH (d:Disruption)-[:AFFECTED]->(c:Chokepoint)<-[:TRANSITS]-(s:Shipment)
WHERE d.ongoing = true AND s.status = "in_transit"
WITH d.name AS disruption, c.name AS chokepoint, count(s) AS shipments_at_sea,
     round(sum(s.value_usd) / 1000000.0) AS value_usd_million
RETURN disruption, chokepoint, shipments_at_sea, value_usd_million
ORDER BY value_usd_million DESC, chokepoint
LIMIT $limit
""",
    },
    {
        "id": "SC14",
        "title": "How much of this graph is real",
        "layer": "both",
        "question": "How many nodes come from public data and how many are generated?",
        "why_graph": ("Provenance is a property on every node and edge, so the "
                      "split is a query, not a claim in a document."),
        "params": {},
        "cypher": """
MATCH (n)
WITH n.provenance AS provenance, count(n) AS nodes
RETURN provenance, nodes
ORDER BY nodes DESC
""",
    },
    {
        "id": "SC15",
        "title": "Logistics performance, ports and airports by economy",
        "layer": "real",
        "question": ("Which economies score highest on the World Bank's Logistics "
                     "Performance Index, and how many ports and large airports "
                     "does each have?"),
        "why_graph": ("Three public sources that share nothing but a country "
                      "code: scores from one, ports from another, airports from "
                      "a third. The country node is where they meet."),
        "params": {"limit": 10},
        "cypher": """
MATCH (p:Port)-[:LOCATED_IN]->(k:Country)
WHERE k.lpi_overall IS NOT NULL
WITH k, count(p) AS ports
MATCH (k)<-[:LOCATED_IN]-(a:Airport)
WITH k.name AS country, k.lpi_overall AS lpi_overall, k.lpi_overall_year AS lpi_year,
     ports, count(a) AS large_airports
RETURN country, lpi_overall, lpi_year, ports, large_airports
ORDER BY lpi_overall DESC, country
LIMIT $limit
""",
    },
    {
        "id": "SC16",
        "title": "How traded goods are classified",
        "layer": "real",
        "question": ("How many Harmonized System chapters fall under each of the "
                     "21 sections of traded goods?"),
        "why_graph": ("The classification is a hierarchy. Products, chapters and "
                      "sections are levels of it, and every generated product "
                      "hangs off a real chapter."),
        "params": {"limit": 8},
        "cypher": """
MATCH (c:ProductCategory)-[:PART_OF]->(i:Industry)
WITH i.hs_section AS section, i.name AS name, count(c) AS chapters
RETURN section, name, chapters
ORDER BY chapters DESC, section
LIMIT $limit
""",
    },
    {
        "id": "SC17",
        "title": "Where to divert when a port goes down",
        "layer": "both",
        "question": ("This port is out. Which ports it already has a sea lane to "
                     "are still open, how far are they, and what do they serve "
                     "today?"),
        "why_graph": ("A diversion is a step across the network, not a row in a "
                      "table: from the port that failed, along its lanes, to "
                      "ports that are not themselves disrupted, and on to what "
                      "each of those already serves."),
        "params": {"port": "Los Angeles", "limit": 10},
        "cypher": """
MATCH (hit:Port)-[lane:CONNECTS_TO]->(alt:Port)
WHERE hit.name = $port
  AND NOT EXISTS { MATCH (:Disruption)-[:AFFECTED]->(alt) }
OPTIONAL MATCH (alt)<-[:SERVED_BY]-(f:Facility)
WITH alt, lane, count(f) AS facilities_served
WITH alt.name AS alternative, alt.iso3 AS country,
     lane.distance_km AS distance_km, lane.transit_days AS transit_days,
     facilities_served
RETURN alternative, country, distance_km, transit_days, facilities_served
ORDER BY distance_km, alternative
LIMIT $limit
""",
    },
    {
        "id": "SC18",
        "title": "Which lanes a chokepoint closure would strand",
        "layer": "synthetic",
        "question": ("If this strait closed, which sea lanes that cross it have "
                     "no way round through one other port, and which have one?"),
        "why_graph": ("Resilience is the absence of a path, and absence is only "
                      "visible to something that looked for one. Counting the "
                      "ways round each lane is a search per lane, not a join."),
        "params": {"chokepoint": "Suez Canal", "limit": 10},
        "cypher": """
MATCH (o:Port)-[direct:CONNECTS_TO]->(d:Port)
WHERE direct.chokepoint_names CONTAINS $chokepoint
OPTIONAL MATCH (o)-[l1:CONNECTS_TO]->(via:Port)-[l2:CONNECTS_TO]->(d)
WHERE NOT l1.chokepoint_names CONTAINS $chokepoint
  AND NOT l2.chokepoint_names CONTAINS $chokepoint
WITH o, d, direct, count(via) AS alternatives
WITH o.name AS origin, d.name AS destination,
     direct.distance_km AS direct_km, alternatives
RETURN origin, destination, direct_km, alternatives
ORDER BY alternatives, direct_km DESC, origin, destination
LIMIT $limit
""",
    },
    {
        "id": "SC19",
        "title": "What going round costs",
        "layer": "synthetic",
        "question": ("For the lanes that do have a way round this strait, how "
                     "much further is it?"),
        "why_graph": ("The answer is the difference between a route and the best "
                      "of its alternatives -- two walks of the same network, "
                      "compared. Neither walk is a row anything holds."),
        "params": {"chokepoint": "Suez Canal", "limit": 10},
        "cypher": """
MATCH (o:Port)-[direct:CONNECTS_TO]->(d:Port)
WHERE direct.chokepoint_names CONTAINS $chokepoint
MATCH (o)-[l1:CONNECTS_TO]->(via:Port)-[l2:CONNECTS_TO]->(d)
WHERE NOT l1.chokepoint_names CONTAINS $chokepoint
  AND NOT l2.chokepoint_names CONTAINS $chokepoint
WITH o, d, direct, min(l1.distance_km + l2.distance_km) AS detour_km
WITH o.name AS origin, d.name AS destination,
     direct.distance_km AS direct_km, detour_km,
     round(detour_km - direct.distance_km) AS extra_km
RETURN origin, destination, direct_km, detour_km, extra_km
ORDER BY extra_km DESC, origin, destination
LIMIT $limit
""",
    },
]

PLACEHOLDER = re.compile(r"\$([a-z_][a-z0-9_]*)")


def get(query_id: str) -> dict:
    for entry in QUERIES:
        if entry["id"] == query_id:
            return entry
    raise KeyError(f"no query {query_id!r}; known: {[q['id'] for q in QUERIES]}")


def render(entry: dict, **overrides) -> str:
    """The query with its parameters filled in as escaped Cypher literals.

    Unknown overrides are an error, not ignored: a misspelt parameter would
    otherwise run the default and return an answer to a different question.
    """
    unknown = set(overrides) - set(entry["params"])
    if unknown:
        raise KeyError(f"{entry['id']} takes {sorted(entry['params'])}, "
                       f"not {sorted(unknown)}")
    values = {**entry["params"], **overrides}
    for name, default in entry["params"].items():
        if type(values[name]) is not type(default) and not (
                isinstance(default, float) and isinstance(values[name], int)):
            raise TypeError(f"{entry['id']}: {name} must be "
                            f"{type(default).__name__}, got {values[name]!r}")

    def fill(match: re.Match) -> str:
        name = match.group(1)
        if name not in values:
            raise KeyError(f"{entry['id']}: ${name} is used in the query but has "
                           f"no default in `params`")
        return cypher_literal(values[name])

    return PLACEHOLDER.sub(fill, entry["cypher"]).strip()
