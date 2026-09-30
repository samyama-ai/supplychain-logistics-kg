// Supply Chain & Logistics Knowledge Graph -- schema
//
// Two layers in one graph, told apart by a property on every node AND edge:
//   provenance: "real"       from a public source
//   provenance: "synthetic"  generated from a seed
// Every node also carries `source`: the dataset's URL, or "generated".
//
// The real layer is places and classifications. Everything that moves or
// happens -- lanes, traffic, disruptions, orders, shipments -- is generated.
//
// Node labels (14): Country, Industry, ProductCategory, Port, Chokepoint,
//   Airport, Disruption, TransitMonth, Product, Company, Facility, Carrier,
//   PurchaseOrder, Shipment
//
// Edge types (27): LOCATED_IN, PART_OF, CONNECTS_TO, DEPENDS_ON, AFFECTED,
//   OBSERVED_AT, CLASSIFIED_AS, COMPONENT_OF, BASED_IN, SUPPLIES,
//   OPERATED_BY, SERVED_BY, STOCKS, PRODUCES, CALLS_AT, PLACED_BY,
//   PLACED_WITH, ORDERS, FULFILS, CONTAINS, CARRIED_BY, SHIPPED_FROM,
//   DELIVERED_TO, ORIGIN, DESTINATION, TRANSITS, IMPACTED_BY
//

// --- Indexes -------------------------------------------------------------
// One on `id` per label: the loader resolves every edge endpoint by id, and an
// unindexed label turns each lookup into a scan. Uniqueness of `id` is a
// LOADER invariant (etl/loader.check_integrity), not a database one.

CREATE INDEX ON :Country(id);
CREATE INDEX ON :Industry(id);
CREATE INDEX ON :ProductCategory(id);
CREATE INDEX ON :Port(id);
CREATE INDEX ON :Chokepoint(id);
CREATE INDEX ON :Airport(id);
CREATE INDEX ON :Disruption(id);
CREATE INDEX ON :TransitMonth(id);
CREATE INDEX ON :Product(id);
CREATE INDEX ON :Company(id);
CREATE INDEX ON :Facility(id);
CREATE INDEX ON :Carrier(id);
CREATE INDEX ON :PurchaseOrder(id);
CREATE INDEX ON :Shipment(id);

// Lookups the query catalog anchors on.
CREATE INDEX ON :Country(iso3);
CREATE INDEX ON :Port(name);
CREATE INDEX ON :Chokepoint(name);
CREATE INDEX ON :Product(name);
CREATE INDEX ON :Disruption(name);

// --- Real edges: relationship shapes --------------------------------------
// (:Port)-[:LOCATED_IN]->(:Country)
// (:Airport)-[:LOCATED_IN]->(:Country)
// (:ProductCategory)-[:PART_OF]->(:Industry)

// --- Generated edges: relationship shapes ---------------------------------
// Between two real nodes. Both ends exist; the connection is invented.
// (:Port)-[:CONNECTS_TO {distance_km, transit_days, chokepoints}]->(:Port)
// (:Country)-[:DEPENDS_ON {import_usd, export_usd, trade_usd}]->(:Port)
//
// From a generated node.
// (:Disruption)-[:AFFECTED]->(:Port)
// (:Disruption)-[:AFFECTED]->(:Chokepoint)
// (:TransitMonth)-[:OBSERVED_AT]->(:Chokepoint)
// (:Product)-[:CLASSIFIED_AS]->(:ProductCategory)
// (:Product)-[:COMPONENT_OF {quantity}]->(:Product)
// (:Company)-[:BASED_IN]->(:Country)
// (:Carrier)-[:BASED_IN]->(:Country)
// (:Company)-[:SUPPLIES {lead_time_days, min_order_qty, unit_price_usd}]->(:Product)
// (:Facility)-[:OPERATED_BY]->(:Company)
// (:Facility)-[:LOCATED_IN]->(:Country)
// (:Facility)-[:SERVED_BY {distance_km}]->(:Port)
// (:Facility)-[:STOCKS {on_hand, safety_stock}]->(:Product)
// (:Facility)-[:PRODUCES {units_per_day}]->(:Product)
// (:Carrier)-[:CALLS_AT {calls}]->(:Port)
// (:PurchaseOrder)-[:PLACED_BY]->(:Company)
// (:PurchaseOrder)-[:PLACED_WITH]->(:Company)
// (:PurchaseOrder)-[:ORDERS]->(:Product)
// (:Shipment)-[:FULFILS]->(:PurchaseOrder)
// (:Shipment)-[:CONTAINS {quantity}]->(:Product)
// (:Shipment)-[:CARRIED_BY]->(:Carrier)
// (:Shipment)-[:SHIPPED_FROM]->(:Facility)
// (:Shipment)-[:DELIVERED_TO]->(:Facility)
// (:Shipment)-[:ORIGIN]->(:Port)
// (:Shipment)-[:ORIGIN]->(:Airport)
// (:Shipment)-[:DESTINATION]->(:Port)
// (:Shipment)-[:DESTINATION]->(:Airport)
// (:Shipment)-[:TRANSITS {sequence}]->(:Chokepoint)
// (:Shipment)-[:IMPACTED_BY {effect}]->(:Disruption)

// --- Invariants, enforced by etl/loader.check_integrity -------------------
// 1. Every node has `provenance` and `source`. A real node never has
//    source "generated"; a synthetic node always does.
// 2. Every edge has `provenance`, and the stamp is earned: an edge is real
//    only if it is one of the three real shapes above AND both its ends are
//    real. A generated lane between two real ports is synthetic. Keep only
//    what is stamped real, nodes and edges, and what is left is exactly what
//    the public sources say.
// 3. Every shipment IMPACTED_BY a disruption was at sea while it was in force.
// 4. Every sea or air shipment has exactly one ORIGIN and one DESTINATION;
//    a road shipment has neither.
