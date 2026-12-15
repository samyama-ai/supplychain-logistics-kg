# Supply Chain & Logistics KG — Design Notes

The full schema, with indexes and invariants, is
[`schema/supplychain_logistics_kg.cypher`](../schema/supplychain_logistics_kg.cypher).
Where the data comes from is [`data-provenance.md`](data-provenance.md).

## Two layers, one graph

Every node and every edge carries `provenance`. Every node also carries `source`.

| `provenance` | `source` | Meaning |
|---|---|---|
| `real` | the dataset's URL | Downloaded from a public source |
| `synthetic` | `generated` | Invented from a seed |

The real layer is places and classifications. Everything that moves or happens
is generated.

## Node labels

### Real

| Label | Count | Key fields |
|---|---:|---|
| Country | 249 | `iso3`, `iso2`, `name`, `region`, `sub_region`, `landlocked_developing`, `lpi_overall`, `lpi_customs`, `lpi_infrastructure`, `lpi_intl_shipments`, `lpi_logistics_quality`, `lpi_tracking`, `lpi_timeliness`, `liner_connectivity`, `container_teu` |
| Port | 978 | `name`, `iso3`, `locode`, `lat`, `lon`, `scale_rank`, `country_match_km` |
| Chokepoint | 10 | `name`, `wikidata_id`, `lat`, `lon` |
| Airport | 1,168 | `iata`, `icao`, `name`, `city`, `iso3`, `lat`, `lon` |
| Industry | 21 | `hs_section`, `hs_section_roman`, `name` |
| ProductCategory | 96 | `hs_chapter`, `name`, `hs_section` |

Every World Bank score on a Country has a companion `_year` property, such as
`lpi_overall_year`. The indicators stop in different years, so a score is never
stored without the year it belongs to. A country with no score has no property
at all, rather than a zero.

`Port.scale_rank` is Natural Earth's cartographic rank, 3 to 8. It is not a
measure of traffic.

### Generated

| Label | Count | Key fields |
|---|---:|---|
| Disruption | 63 | `name`, `kind`, `scope`, `from_date`, `to_date`, `ongoing`, `severity` |
| TransitMonth | 440 | `chokepoint`, `period`, `year`, `month`, `shipments`, `teu`, `value_usd` |
| Product | 110 | `sku`, `name`, `kind`, `family`, `hs_chapter`, `unit_cost_usd`, `unit_weight_kg` |
| Company | 600 | `name`, `role`, `tier`, `iso3`, `employees`, `reliability` |
| Facility | 808 | `name`, `kind`, `iso3`, `capacity_pallets`, `cold_chain`, `gateway_km` |
| Carrier | 44 | `name`, `mode`, `iso3`, `fleet_size`, `on_time_rate` |
| PurchaseOrder | 9,000 | `po_number`, `order_date`, `quantity`, `unit_price_usd`, `value_usd`, `incoterm`, `status` |
| Shipment | 9,781 | `mode`, `status`, `depart_date`, `planned_arrival`, `arrival_date`, `delay_days`, `on_time`, `rerouted`, `distance_km`, `distance_basis`, `value_usd`, `teu` |

`Disruption.scope` is `chokepoint` or `port`. `Disruption.kind` is
`disruption`, `restriction`, `storm`, `strike`, `flood`, `congestion` or
`earthquake`. Every name begins `Scenario:`.

`Company.role` is `supplier`, `manufacturer`, `distributor` or `retailer`.
`Product.kind` is `raw`, `component` or `finished_good`.
`Shipment.mode` is `sea`, `air` or `road`.

`Shipment.status` is `delivered`, `in_transit` or `booked`. Only a delivered
shipment has `arrival_date` and `on_time`. They are left off the others rather
than guessed.

`Shipment.distance_basis` says where the distance came from:

| Value | Meaning |
|---|---|
| `measured_via_chokepoints` | Sea. Measured between the two ports through the chokepoints on the route |
| `great_circle` | Air. Straight-line distance between the two airports |
| `invented` | Road. No route exists to measure |

## Edge types

### Real

| Edge | From → To | Properties | Count |
|---|---|---|---:|
| LOCATED_IN | Port, Airport → Country | | 2,146 |
| PART_OF | ProductCategory → Industry | | 96 |

### Generated, between two real nodes

Both ends exist. The connection is invented.

| Edge | From → To | Properties | Count |
|---|---|---|---:|
| CONNECTS_TO | Port → Port | `distance_km`, `transit_days`, `chokepoints`, `chokepoint_names` | 7,824 |
| DEPENDS_ON | Country → Port | `import_usd`, `export_usd`, `trade_usd` | 487 |

### Generated, from a generated node

| Edge | From → To | Properties | Count |
|---|---|---|---:|
| AFFECTED | Disruption → Port, Chokepoint | | 162 |
| OBSERVED_AT | TransitMonth → Chokepoint | | 440 |
| LOCATED_IN | Facility → Country | | 808 |
| CLASSIFIED_AS | Product → ProductCategory | | 110 |
| COMPONENT_OF | Product → Product | `quantity` | 173 |
| BASED_IN | Company, Carrier → Country | | 644 |
| SUPPLIES | Company → Product | `lead_time_days`, `min_order_qty`, `unit_price_usd` | 889 |
| OPERATED_BY | Facility → Company | | 808 |
| SERVED_BY | Facility → Port | `distance_km` | 808 |
| STOCKS | Facility → Product | `on_hand`, `safety_stock` | 2,409 |
| PRODUCES | Facility → Product | `units_per_day` | 549 |
| CALLS_AT | Carrier → Port | `calls` | 6,206 |
| PLACED_BY | PurchaseOrder → Company | | 9,000 |
| PLACED_WITH | PurchaseOrder → Company | | 9,000 |
| ORDERS | PurchaseOrder → Product | | 9,000 |
| FULFILS | Shipment → PurchaseOrder | | 9,781 |
| CONTAINS | Shipment → Product | `quantity` | 9,781 |
| CARRIED_BY | Shipment → Carrier | | 9,781 |
| SHIPPED_FROM | Shipment → Facility | | 9,781 |
| DELIVERED_TO | Shipment → Facility | | 9,781 |
| ORIGIN | Shipment → Port, Airport | | 9,610 |
| DESTINATION | Shipment → Port, Airport | | 9,610 |
| TRANSITS | Shipment → Chokepoint | `sequence` | 12,328 |
| IMPACTED_BY | Shipment → Disruption | `effect` | 2,137 |

`LOCATED_IN` is the one edge type drawn by both layers. It is real when it
leaves a Port or an Airport and generated when it leaves a Facility.

`IMPACTED_BY.effect` is `rerouted`, `delayed_at_chokepoint` or
`delayed_at_port`.

`DEPENDS_ON` values are totals over the whole generated period, January 2023
to August 2026, not a rate.

## Design decisions

**Edges carry provenance, not only nodes.** A generated sea lane joins two real
ports. The provenance of its ends says nothing about the lane, so without a
stamp of its own an invented distance would be indistinguishable from a
published one.

**A month of traffic is a node, not a property.** Chokepoint traffic is a time
series. Making each month a `TransitMonth` node lets a query line up two
chokepoints on the same months, which is how a diversion shows up.

**Generated totals are counted, not drawn.** Monthly traffic, port calls and
port dependence are all counted from the generated shipments. A second set of
invented figures would disagree with the first.

**A disruption's effect sits on the edge.** Whether a shipment was rerouted or
held is a fact about that shipment and that event together. A shipment hit by
two events carries two effects.

**Ids are readable and deterministic.** `country:CHE`, `hs:85`,
`chokepoint:Q899`, `shipment:000042`. A port's id is its Natural Earth id, a
chokepoint's its Wikidata id, and the same seed always produces the same
generated ids.
