// The ten queries of the demo, in the order it runs them.
// Written by `python -m demo.demo --write-cypher`. Do not edit.

// 1. How much of this graph is real  (SC14, layer: both)
// First, what is this graph made of?
MATCH (n)
WITH n.provenance AS provenance, count(n) AS nodes
RETURN provenance, nodes
ORDER BY nodes DESC;

// 2. Logistics performance, ports and airports by economy  (SC15, layer: real)
// The real layer: economies, their logistics scores, ports and airports.
MATCH (p:Port)-[:LOCATED_IN]->(k:Country)
WHERE k.lpi_overall IS NOT NULL
WITH k, count(p) AS ports
MATCH (k)<-[:LOCATED_IN]-(a:Airport)
WITH k.name AS country, k.lpi_overall AS lpi_overall, k.lpi_overall_year AS lpi_year,
     ports, count(a) AS large_airports
RETURN country, lpi_overall, lpi_year, ports, large_airports
ORDER BY lpi_overall DESC, country
LIMIT 10;

// 3. The longest sea lanes out of a port  (SC04, layer: both)
// Sea lanes are measured between real ports. From Singapore:
MATCH (a:Port)-[l:CONNECTS_TO]->(b:Port)
WHERE a.name = "Singapore"
MATCH (b)-[:LOCATED_IN]->(k:Country)
WITH b.name AS to_port, k.name AS country, l.distance_km AS distance_km,
     l.transit_days AS transit_days, l.chokepoints AS chokepoints
RETURN to_port, country, distance_km, transit_days, chokepoints
ORDER BY distance_km DESC, to_port
LIMIT 8;

// 4. Value at sea through each chokepoint  (SC05, layer: both)
// Now the supply chain. How much value passes each chokepoint?
MATCH (s:Shipment)-[:TRANSITS]->(c:Chokepoint)
WITH c.name AS chokepoint, count(s) AS shipments,
     round(sum(s.value_usd) / 1000000.0) AS value_usd_million
RETURN chokepoint, shipments, value_usd_million
ORDER BY value_usd_million DESC, chokepoint;

// 5. What a chokepoint disruption does to traffic  (SC01, layer: both)
// In the scenario, the Red Sea route is disrupted from June 2024. Watch the shipments move.
MATCH (t:TransitMonth)-[:OBSERVED_AT]->(c:Chokepoint)
WHERE t.period >= "2024-01" AND t.period <= "2024-12"
  AND (c.name = "Suez Canal" OR c.name = "Cape of Good Hope")
WITH t.period AS month,
     sum(CASE WHEN c.name = "Suez Canal" THEN t.shipments ELSE 0 END) AS via_suez,
     sum(CASE WHEN c.name = "Cape of Good Hope" THEN t.shipments ELSE 0 END) AS via_cape
RETURN month, via_suez, via_cape
ORDER BY month;

// 6. What rerouting costs against waiting  (SC07, layer: synthetic)
// What did each disruption do to the shipments it caught?
MATCH (s:Shipment)-[i:IMPACTED_BY]->(d:Disruption)
WITH d.name AS disruption, i.effect AS effect, count(s) AS shipments,
     round(avg(s.delay_days)) AS avg_delay_days
WHERE shipments >= 20
RETURN disruption, effect, shipments, avg_delay_days
ORDER BY shipments DESC, disruption;

// 7. Who a disruption hurt  (SC06, layer: synthetic)
// Which buyers took the most damage?
MATCH (d:Disruption)<-[:IMPACTED_BY]-(s:Shipment)-[:FULFILS]->(o:PurchaseOrder),
      (o)-[:PLACED_BY]->(b:Company)
WHERE d.name = "Scenario: Red Sea route disrupted"
WITH b.name AS buyer, b.iso3 AS country, count(s) AS shipments,
     round(sum(s.value_usd) / 1000000.0) AS value_usd_million,
     round(avg(s.delay_days)) AS avg_delay_days
RETURN buyer, country, shipments, value_usd_million, avg_delay_days
ORDER BY value_usd_million DESC, buyer
LIMIT 10;

// 8. Where a landlocked economy's trade goes  (SC03, layer: both)
// Austria has no coast. Which ports does it depend on?
MATCH (c:Country)-[d:DEPENDS_ON]->(p:Port)
WHERE c.iso3 = "AUT"
MATCH (p)-[:LOCATED_IN]->(home:Country)
WITH p.name AS port, home.name AS port_country,
     round(d.import_usd / 1000000.0) AS imports_usd_million,
     round(d.export_usd / 1000000.0) AS exports_usd_million,
     d.trade_usd AS trade
RETURN port, port_country, imports_usd_million, exports_usd_million
ORDER BY trade DESC, port
LIMIT 8;

// 9. Finished goods that hang on one raw material  (SC08, layer: synthetic)
// Which finished goods hang on lithium carbonate?
MATCH (raw:Product)-[:COMPONENT_OF*1..4]->(f:Product)
WHERE raw.name = "Lithium carbonate" AND f.kind = "finished_good"
WITH DISTINCT f.name AS finished_good, f.family AS family, f.unit_cost_usd AS unit_cost_usd
RETURN finished_good, family, unit_cost_usd
ORDER BY finished_good;

// 10. Open orders exposed to a disruption still in force  (SC13, layer: both)
// And what is exposed right now?
MATCH (d:Disruption)-[:AFFECTED]->(c:Chokepoint)<-[:TRANSITS]-(s:Shipment)
WHERE d.ongoing = true AND s.status = "in_transit"
WITH d.name AS disruption, c.name AS chokepoint, count(s) AS shipments_at_sea,
     round(sum(s.value_usd) / 1000000.0) AS value_usd_million
RETURN disruption, chokepoint, shipments_at_sea, value_usd_million
ORDER BY value_usd_million DESC, chokepoint
LIMIT 10;
