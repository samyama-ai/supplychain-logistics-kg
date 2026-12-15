# Taxonomies

The hierarchies in this graph, and every property whose value comes from a
fixed list.

The classes and relations are in [`ontology.md`](ontology.md). The external
standards behind the real taxonomies are in [`standards.md`](standards.md).

A test checks every value list under "Controlled vocabularies" against the
built graph. A value added to the data and not to this file fails it.

## Hierarchies

### Goods

Three levels. The top two are the Harmonized System, which is real. The third
is generated.

```
Industry            21   HS section          real
  ProductCategory   96   HS chapter          real
    Product        110   generated good      generated
```

`(:Product)-[:CLASSIFIED_AS]->(:ProductCategory)-[:PART_OF]->(:Industry)`

| HS section | Name | Chapters | Generated products |
|---:|---|---:|---:|
| 1 | Live animals; animal products | 5 | 0 |
| 2 | Vegetable products | 9 | 2 |
| 3 | Animal or vegetable fats and oils | 1 | 0 |
| 4 | Prepared foodstuffs; beverages; tobacco | 9 | 8 |
| 5 | Mineral products | 3 | 1 |
| 6 | Products of the chemical or allied industries | 11 | 13 |
| 7 | Plastics and rubber | 2 | 14 |
| 8 | Hides, skins and leather | 3 | 0 |
| 9 | Wood and articles of wood | 3 | 4 |
| 10 | Pulp, paper and paperboard | 3 | 1 |
| 11 | Textiles and textile articles | 14 | 8 |
| 12 | Footwear and headgear | 4 | 4 |
| 13 | Stone, ceramic and glass | 3 | 2 |
| 14 | Pearls, precious stones and metals | 1 | 0 |
| 15 | Base metals and articles of base metal | 11 | 18 |
| 16 | Machinery and electrical equipment | 2 | 27 |
| 17 | Vehicles, aircraft and vessels | 4 | 5 |
| 18 | Optical, measuring and medical instruments | 3 | 0 |
| 19 | Arms and ammunition | 1 | 0 |
| 20 | Miscellaneous manufactured articles | 3 | 3 |
| 21 | Works of art and antiques | 1 | 0 |

Section names are shortened here. The graph holds the full name from the
source. Seven sections have no generated product.

### Bills of materials

A second hierarchy over Product, by composition rather than classification. It
is at most three levels deep.

```
finished_good   45    e.g. Lithium-ion battery pack Pro
  component     36    e.g. Lithium-ion cell
    raw         29    e.g. Lithium carbonate
```

`(:Product)-[:COMPONENT_OF]->(:Product)`, pointing from input to output.

The 110 products fall into 15 families:

| Family | Products |
|---|---:|
| Bottled fruit juice | 8 |
| City bicycle | 8 |
| Compound fertiliser | 6 |
| Cotton T-shirt | 7 |
| Electric motor | 9 |
| Generic tablets, blister pack | 7 |
| Household refrigerator | 7 |
| Instant coffee, glass jar | 6 |
| Laptop computer | 8 |
| Lithium-ion battery pack | 8 |
| Office chair | 8 |
| Passenger car tyre | 8 |
| Plywood panel | 5 |
| Running shoes | 7 |
| Solar panel | 8 |

Each family has three finished goods: Standard, Plus and Pro.

### Places

```
Country.region        5    e.g. Europe
  Country.sub_region  17   e.g. Western Europe
    Country          249
      Port           978
      Airport      1,168
```

Region and sub-region are properties of Country, not nodes. One country,
Antarctica, has neither.

### Sea basins

Used by the generator to route shipments. Not stored in the graph. Each port is
placed in one of 16 basins by its coordinates.

| Basin | Ports | Basin | Ports |
|---|---:|---|---:|
| `N_EUROPE` | 188 | `BALTIC` | 55 |
| `NA_EAST` | 173 | `SE_ASIA` | 37 |
| `MED` | 114 | `W_AFRICA` | 33 |
| `E_ASIA` | 87 | `SA_WEST` | 28 |
| `OCEANIA` | 70 | `INDIAN_N` | 26 |
| `SA_EAST` | 63 | `BLACK_SEA` | 17 |
| `NA_WEST` | 56 | `E_AFRICA` | 12 |
| `PERSIAN_GULF` | 11 | `RED_SEA` | 8 |

## Controlled vocabularies

Each heading names the property. Every value that occurs in the graph is
listed, and no other.

### Node.provenance

| Value | Meaning |
|---|---|
| `real` | From a public source |
| `synthetic` | Generated from a seed |

### Country.region

| Value | Meaning |
|---|---|
| `Africa` | |
| `Americas` | North, Central and South America and the Caribbean |
| `Asia` | Includes the Middle East |
| `Europe` | Includes Russia |
| `Oceania` | |

### Port.scale_rank

Natural Earth's cartographic rank. Not a measure of traffic.

| Value | Meaning |
|---|---|
| `3` | Most prominent on the map |
| `4` | |
| `5` | |
| `6` | |
| `7` | |
| `8` | Least prominent |

### Company.role

| Value | Meaning |
|---|---|
| `supplier` | Sells raw materials or components |
| `manufacturer` | Buys inputs, makes finished goods in plants |
| `distributor` | Buys finished goods to sell on |
| `retailer` | Buys finished goods to sell to consumers |

### Company.tier

Set on suppliers only.

| Value | Meaning |
|---|---|
| `1` | Supplies at least one component |
| `2` | Supplies raw materials only |

### Facility.kind

| Value | Meaning |
|---|---|
| `plant` | Makes finished goods. Manufacturers only. |
| `warehouse` | Holds stock |
| `distribution_center` | Holds finished goods for onward delivery |
| `cross_dock` | Transfers goods between vehicles with little storage |

### Product.kind

| Value | Meaning |
|---|---|
| `raw` | An input that has no inputs of its own in this graph |
| `component` | A made part that goes into a finished good |
| `finished_good` | What distributors and retailers buy |

### Carrier.mode

| Value | Meaning |
|---|---|
| `ocean` | Carries sea shipments |
| `air` | Carries air shipments |
| `road` | Carries road shipments |

### Shipment.mode

| Value | Meaning |
|---|---|
| `sea` | Between two ports. Supplier and buyer are in different countries. |
| `air` | Between two airports. Only for the four product families marked air-eligible. |
| `road` | Supplier and buyer are in the same country |

A sea shipment is carried by an `ocean` carrier. The two words differ because
one names the route and the other the business.

### Shipment.status

| Value | Meaning |
|---|---|
| `booked` | Departure is after 31 August 2026, the date the generated world stops |
| `in_transit` | Departed, not yet arrived by that date |
| `delivered` | Arrived |

### Shipment.distance_basis

| Value | Meaning |
|---|---|
| `measured_via_chokepoints` | Sea. Measured between the ports through the chokepoints crossed. |
| `great_circle` | Air. Straight-line distance. |
| `invented` | Road. No route exists to measure. |

### PurchaseOrder.status

Derived from the order's shipments.

| Value | Meaning |
|---|---|
| `open` | Every shipment is booked |
| `in_progress` | Some shipment has departed and not all have arrived |
| `delivered` | Every shipment has arrived |

### PurchaseOrder.incoterm

Assigned at random. It has no effect on any other value in the graph.

| Value | Meaning |
|---|---|
| `EXW` | Ex Works |
| `FCA` | Free Carrier |
| `FOB` | Free On Board |
| `CIF` | Cost, Insurance and Freight |
| `DAP` | Delivered At Place |

### Disruption.scope

| Value | Meaning |
|---|---|
| `chokepoint` | Affects one or more chokepoints |
| `port` | Affects one or more ports |

### Disruption.kind

| Value | Scope | Meaning |
|---|---|---|
| `disruption` | chokepoint | The route is unsafe; most traffic diverts |
| `restriction` | chokepoint | Transit is limited; traffic waits |
| `storm` | port | Reaches ports within 250 km |
| `flood` | port | Reaches ports within 250 km |
| `earthquake` | port | Reaches ports within 250 km |
| `strike` | port | One port only |
| `congestion` | port | One port only |

### Disruption.severity

Assigned at random. It has no effect on any other value in the graph.

| Value | Meaning |
|---|---|
| `amber` | |
| `red` | |

### IMPACTED_BY.effect

| Value | Meaning |
|---|---|
| `rerouted` | The shipment took a longer route to avoid the chokepoint |
| `delayed_at_chokepoint` | The shipment crossed the chokepoint and was held up |
| `delayed_at_port` | The shipment's origin or destination port was affected |

## Identifiers

Every node id is `prefix:value`. The prefix names the class.

| Class | Pattern | Example | Value is |
|---|---|---|---|
| Country | `country:<iso3>` | `country:AUT` | ISO 3166-1 alpha-3 |
| Port | `port:<ne_id>` | `port:1730087247` | Natural Earth id |
| Chokepoint | `chokepoint:<qid>` | `chokepoint:Q899` | Wikidata id |
| Airport | `airport:<iata>` | `airport:SIN` | IATA code |
| Industry | `industry:<nn>` | `industry:16` | HS section, two digits |
| ProductCategory | `hs:<nn>` | `hs:85` | HS chapter |
| Disruption | `disruption:<nnnn>` | `disruption:0001` | Serial |
| TransitMonth | `transit:<qid>:<yyyy-mm>` | `transit:Q899:2024-06` | Chokepoint and month |
| Product | `product:<nnnn>` | `product:0042` | Serial |
| Company | `company:<nnnnn>` | `company:00007` | Serial |
| Facility | `facility:<nnnnn>` | `facility:00311` | Serial |
| Carrier | `carrier:<nnnn>` | `carrier:0003` | Serial |
| PurchaseOrder | `po:<nnnnnn>` | `po:000042` | Serial |
| Shipment | `shipment:<nnnnnn>` | `shipment:000042` | Serial |

Serial ids are stable for a given seed and scale. They change if either does.
