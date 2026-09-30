# Ontology

What kinds of thing this graph holds, how they relate, and what must always be
true of them.

This is the conceptual model. The physical schema, with indexes, is
[`schema/supplychain_logistics_kg.cypher`](../schema/supplychain_logistics_kg.cypher).
Property lists and counts are in [`schema.md`](schema.md). The allowed values
of each coded property are in [`taxonomy.md`](taxonomy.md).

It is written as prose and tables. No OWL or RDF file is published.

## Scope

The graph answers one family of question: **when something happens at a place,
what does it do to the goods that were going through it?**

So it models four things and the links between them:

| Domain | Classes | Layer |
|---|---|---|
| Geography | Country, Port, Chokepoint, Airport | real |
| Classification | Industry, ProductCategory | real |
| Network and events | Disruption, TransitMonth, and the sea lanes between ports | generated |
| Supply chain | Company, Facility, Product, Carrier, PurchaseOrder, Shipment | generated |

Out of scope: vessels, containers, road and rail networks, prices over time,
customs documents, people.

## Two properties every thing has

| Property | On | Values |
|---|---|---|
| `provenance` | every node and every edge | `real`, `synthetic` |
| `source` | every node | the dataset's URL, or `generated` |

`provenance` is the top-level split of the whole ontology. Every class belongs
to exactly one layer, and no class has instances in both.

## Classes

### Geography

| Class | Definition | Identified by |
|---|---|---|
| **Country** | A country or territory with an ISO 3166-1 code. Includes dependent territories such as Hong Kong. | `iso3` |
| **Port** | A sea or inland port at a fixed position. | Natural Earth id |
| **Chokepoint** | A narrow passage that sea routes between basins must cross: a canal, a strait or a cape. | Wikidata id |
| **Airport** | A large airport with an IATA code. | `iata` |

### Classification

| Class | Definition | Identified by |
|---|---|---|
| **Industry** | One of the 21 sections of the Harmonized System: a broad group of traded goods. | `hs_section` |
| **ProductCategory** | One of the two-digit chapters of the Harmonized System. | `hs_chapter` |

### Network and events

| Class | Definition | Identified by |
|---|---|---|
| **Disruption** | A scenario event, with a start and possibly an end, that affects one or more ports or chokepoints. | serial id |
| **TransitMonth** | One calendar month of traffic through one chokepoint. An observation, not a thing. | chokepoint and month |

### Supply chain

| Class | Definition | Identified by |
|---|---|---|
| **Company** | An organisation that supplies, makes, distributes or sells products. | serial id |
| **Facility** | A site a company operates: a plant, a warehouse, a distribution centre or a cross-dock. | serial id |
| **Product** | A kind of good at the level a purchase order names it: a raw material, a component or a finished good. Not an individual item. | `sku` |
| **Carrier** | An organisation that moves shipments by sea, air or road. | serial id |
| **PurchaseOrder** | A buyer's order to one supplier for a quantity of one product. | `po_number` |
| **Shipment** | One movement of goods from a supplier's facility to a buyer's, in fulfilment of a purchase order. | serial id |

### Things that look alike and are not

| Pair | Difference |
|---|---|
| Industry, ProductCategory, Product | Three levels of one hierarchy. The first two are real classifications. A Product is a generated good that is *classified under* a ProductCategory. |
| Company, Carrier | A Company owns or buys goods. A Carrier only moves them, and never places or receives an order. |
| Port, Facility | A Port is a real public place. A Facility is a generated private site that a port serves. |
| Disruption, TransitMonth | A Disruption is an event with a cause. A TransitMonth is a measurement that may show the event's effect. |

## Relations

Cardinality reads left to right: `1` exactly one, `0..1` at most one, `*` any
number. "Each Port is LOCATED_IN exactly one Country."

### Real

| Relation | Domain | Range | Cardinality | Meaning |
|---|---|---|---|---|
| LOCATED_IN | Port, Airport | Country | 1 | The place lies in this country |
| PART_OF | ProductCategory | Industry | 1 | The chapter belongs to this section |

### Generated, between two real things

| Relation | Domain | Range | Cardinality | Meaning |
|---|---|---|---|---|
| CONNECTS_TO | Port | Port | * | A sea lane is assumed to run from one to the other. Directed. |
| DEPENDS_ON | Country | Port | * | The economy's generated trade moves through this port |

### Generated

| Relation | Domain | Range | Cardinality | Meaning |
|---|---|---|---|---|
| AFFECTED | Disruption | Port, Chokepoint | 1..* | The event impairs this place |
| OBSERVED_AT | TransitMonth | Chokepoint | 1 | The month's traffic was counted here |
| LOCATED_IN | Facility | Country | 1 | The site lies in this country |
| CLASSIFIED_AS | Product | ProductCategory | 1 | The good falls under this HS chapter |
| COMPONENT_OF | Product | Product | * | The first is an input to the second |
| BASED_IN | Company, Carrier | Country | 1 | The organisation's home country |
| SUPPLIES | Company | Product | * | The company offers this product for sale |
| OPERATED_BY | Facility | Company | 1 | The company runs the site |
| SERVED_BY | Facility | Port | 1 | The site's goods enter and leave through this port |
| STOCKS | Facility | Product | * | The site holds inventory of this product |
| PRODUCES | Facility | Product | * | The plant makes this product |
| CALLS_AT | Carrier | Port | * | The carrier has carried shipments to or from here |
| PLACED_BY | PurchaseOrder | Company | 1 | The buyer |
| PLACED_WITH | PurchaseOrder | Company | 1 | The supplier |
| ORDERS | PurchaseOrder | Product | 1 | What was ordered |
| FULFILS | Shipment | PurchaseOrder | 1 | The order this shipment delivers against |
| CONTAINS | Shipment | Product | 1 | What is being moved |
| CARRIED_BY | Shipment | Carrier | 1 | Who moves it |
| SHIPPED_FROM | Shipment | Facility | 1 | The supplier's site |
| DELIVERED_TO | Shipment | Facility | 1 | The buyer's site |
| ORIGIN | Shipment | Port, Airport | 0..1 | Where the international leg starts |
| DESTINATION | Shipment | Port, Airport | 0..1 | Where the international leg ends |
| TRANSITS | Shipment | Chokepoint | * | The voyage crosses this chokepoint, in `sequence` order |
| IMPACTED_BY | Shipment | Disruption | * | The event changed this shipment's voyage |

A purchase order may be fulfilled by one or two shipments.

## Rules

These hold for every graph the loader will load. Rules 1 to 5 are enforced by
`etl/loader.check_integrity` before every load; the rest by the test suite.

| # | Rule |
|---|---|
| 1 | Every node has `provenance` and `source`. A real node never has source `generated`; a generated node always does. |
| 2 | Every edge has `provenance`. An edge is real only if it is one of the two real relations above and both its ends are real. |
| 3 | A shipment is IMPACTED_BY a disruption only if it was at sea while the disruption was in force. |
| 4 | A sea or air shipment has exactly one ORIGIN and one DESTINATION. A road shipment has neither. |
| 5 | Every identifier is unique across the whole graph. |
| 6 | Every product has at least two companies that supply it. |
| 7 | Only a delivered shipment has `arrival_date` and `on_time`. |
| 8 | A rerouted shipment does not transit the chokepoints it was rerouted around. |
| 9 | A TransitMonth's count equals the number of generated shipments that crossed that chokepoint in that month. |
| 10 | Every disruption's name begins `Scenario:`. |

Rule 2 has a consequence worth stating: **keep only what is stamped real, and
what remains is exactly what the public sources say.**

## Closest equivalents elsewhere

For a reader who knows another vocabulary. These are the nearest matches, not
a formal mapping, and no such mapping is published or tested.

| Class | Nearest equivalent |
|---|---|
| Country | schema.org `Country` |
| Airport | schema.org `Airport` |
| Company, Carrier | schema.org `Organization` |
| Product | schema.org `Product`; a GS1 trade item, at the class level |
| PurchaseOrder | schema.org `Order` |
| Shipment | schema.org `ParcelDelivery`, loosely; a GS1 shipment |
| ProductCategory, Industry | Harmonized System chapter and section |

## Changing the ontology

A class or relation is added in five places, and the tests fail until all five
agree:

1. The header and relationship shapes in the schema file.
2. `NODE_LABELS` in `etl/loader.py`, and `REAL_EDGES` if the relation is real.
3. The code that builds it, in `etl/real_layer.py` or `etl/generate.py`.
4. `README.md`, `DATASET_CARD.md`, `docs/schema.md` and this file.
5. `docs/taxonomy.md`, if it has a coded property.
