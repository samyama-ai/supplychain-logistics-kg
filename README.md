# Supply Chain & Logistics Knowledge Graph

**23,368 nodes. 134,149 edges. Real countries, ports, chokepoints and airports
from 8 public sources, with a generated supply chain running between them.**

> Part of the **Samyama** ecosystem — loaded into and queried via the graph engine at [samyama-ai/samyama-graph](https://github.com/samyama-ai/samyama-graph).
> This repo holds the loader and source-data specifics for the KG.

![Supply chain and logistics demo](demo/supplychain-logistics-kg.gif)

<a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache_2.0-blue" alt="License"></a>

---

## What is real and what is not

| Layer | Nodes | Edges | What it holds |
|---|---:|---:|---|
| **Real** | 2,522 | 2,242 | Countries and their World Bank logistics scores, ports, chokepoints, airports, product codes |
| **Generated** | 20,846 | 131,907 | Sea lanes, traffic, disruptions, companies, facilities, products, purchase orders, shipments, carriers |

**The places are real. What happens between them is generated.** No source
free of restrictions on use publishes port traffic, trade flows or disruption
events, and nobody publishes who buys what from whom. All of that is invented
from a seed: company names are coined, and disruptions are scenarios with
invented dates.

**What the generated layer demonstrates, it does not report.** Its numbers
describe no real company, event or trade flow.

Every node and edge carries `provenance` (`real` or `synthetic`), so any query
can tell the two apart.

## Terms of use

Every source is public domain or CC BY 4.0, so the graph may be used for any
purpose, including commercial use and public display. One credit is owed:

> Source: World Bank, World Development Indicators.

Details are in [`docs/data-provenance.md`](docs/data-provenance.md).

---

## A question on real data

> *"Which economies score highest on the World Bank's Logistics Performance
> Index, and how many ports and large airports does each have?"*

```cypher
MATCH (p:Port)-[:LOCATED_IN]->(k:Country)
WHERE k.lpi_overall IS NOT NULL
WITH k, count(p) AS ports
MATCH (k)<-[:LOCATED_IN]-(a:Airport)
WITH k.name AS country, k.lpi_overall AS lpi_overall, k.lpi_overall_year AS lpi_year,
     ports, count(a) AS large_airports
RETURN country, lpi_overall, lpi_year, ports, large_airports
ORDER BY lpi_overall DESC, country
LIMIT 10
```

| Country | LPI | Year | Ports | Large airports |
|---|---:|---:|---:|---:|
| Singapore | 4.3 | 2022 | 1 | 1 |
| Finland | 4.2 | 2022 | 10 | 10 |
| Denmark | 4.1 | 2022 | 22 | 5 |
| Germany | 4.1 | 2022 | 15 | 22 |
| Netherlands | 4.1 | 2022 | 7 | 5 |

Three sources meet on the country: scores from the World Bank, ports from
Natural Earth, airports from OurAirports. The port count is of ports in Natural
Earth's list, which is partial.

## A question on generated data

In the scenario, the Red Sea route is disrupted from June 2024.

> *"Month by month, how many of our shipments went through the Suez Canal and
> how many went round the Cape of Good Hope?"*

```cypher
MATCH (t:TransitMonth)-[:OBSERVED_AT]->(c:Chokepoint)
WHERE t.period >= "2024-01" AND t.period <= "2024-12"
  AND (c.name = "Suez Canal" OR c.name = "Cape of Good Hope")
WITH t.period AS month,
     sum(CASE WHEN c.name = "Suez Canal" THEN t.shipments ELSE 0 END) AS via_suez,
     sum(CASE WHEN c.name = "Cape of Good Hope" THEN t.shipments ELSE 0 END) AS via_cape
RETURN month, via_suez, via_cape
ORDER BY month
```

| Month | Via Suez | Via the Cape |
|---|---:|---:|
| 2024-01 | 49 | 30 |
| 2024-02 | 53 | 18 |
| 2024-03 | 68 | 37 |
| 2024-04 | 61 | 28 |
| 2024-05 | 29 | 44 |
| **2024-06** | **18** | **54** |
| 2024-07 | 24 | 70 |
| 2024-08 | 21 | 68 |
| 2024-09 | 22 | 64 |
| 2024-10 | 36 | 70 |
| 2024-11 | 17 | 86 |
| 2024-12 | 16 | 72 |

The two chokepoints are real places. The shipments, the scenario and its date
are generated, so these counts describe nothing real. May already shifts
because a shipment that sails in May is still at sea in June.

---

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

python -m etl.download_data          # fetch the 8 public sources into data/raw/
python -m etl.loader --dry-run       # build and check the graph; no engine needed
python -m demo.demo                  # narrated demo on the embedded engine
pytest                               # needs no download
```

The download takes about two minutes. No account or API key is needed.

### Load into a running Samyama server

```bash
python -m etl.loader --url http://127.0.0.1:8080
```

Give this graph a server of its own. `--reset` deletes **everything** on the
server it is pointed at, including any other graph held there.

### Export and import a snapshot

A loaded graph can be saved as a `.sgsnap` file and loaded again in under two
seconds, against about 140 seconds for a load from source.

```bash
# export a tenant
curl -X POST -o data/snapshots/supplychain-logistics.sgsnap \
  http://127.0.0.1:8081/api/tenants/supplychain-logistics/snapshot/export

# import it into a tenant that already exists
curl -X POST http://127.0.0.1:8081/api/tenants/supplychain-logistics/snapshot/import \
  -F "file=@data/snapshots/supplychain-logistics.sgsnap"
```

The snapshot holds the downloaded data as well as the generated layer, so it
falls under the sources' terms and the World Bank credit goes with it. `data/`
is git-ignored; the snapshot is not committed.

### Loader options

| Option | Default | |
|---|---|---|
| `--layers real` | `all` | Load only the public data |
| `--scale 0.2` | `1.0` | Size of the generated supply chain |
| `--seed` | `20260929` | Same seed, same graph |
| `--dry-run` | | Write the load as Cypher to `data/generated/load.cypher` |

The embedded engine is in-process. A graph loaded into it is gone when the
command exits, so the demo, the benchmark and the MCP server each load their
own at start-up.

---

## Schema

<!-- schema:begin -->
<!-- samyama schema supplychain-logistics-kg.sgsnap | Samyama Graph v1.20.0 | sha256 eaf420d561db7cc6b720045c5fe808aefb02428408ac051520bc1a31eb9c33e1 | 2026-12-24 -->
```mermaid
graph LR
    Airport["Airport<br/>1166"]
    Carrier["Carrier<br/>44"]
    Chokepoint["Chokepoint<br/>10"]
    Company["Company<br/>600"]
    Country["Country<br/>249"]
    Disruption["Disruption<br/>63"]
    Facility["Facility<br/>808"]
    Industry["Industry<br/>21"]
    Port["Port<br/>978"]
    Product["Product<br/>110"]
    ProductCategory["ProductCategory<br/>96"]
    PurchaseOrder["PurchaseOrder<br/>9000"]
    Shipment["Shipment<br/>9782"]
    TransitMonth["TransitMonth<br/>440"]
    Airport -->|"LOCATED_IN (1166)"| Country
    Carrier -->|"BASED_IN (44)"| Country
    Carrier -->|"CALLS_AT (6202)"| Port
    Company -->|"BASED_IN (600)"| Country
    Company -->|"SUPPLIES (889)"| Product
    Country -->|"DEPENDS_ON (487)"| Port
    Disruption -->|"AFFECTED (4)"| Chokepoint
    Disruption -->|"AFFECTED (158)"| Port
    Facility -->|"LOCATED_IN (808)"| Country
    Facility -->|"OPERATED_BY (808)"| Company
    Facility -->|"PRODUCES (549)"| Product
    Facility -->|"SERVED_BY (808)"| Port
    Facility -->|"STOCKS (2409)"| Product
    Port -->|"CONNECTS_TO (7824)"| Port
    Port -->|"LOCATED_IN (978)"| Country
    Product -->|"CLASSIFIED_AS (110)"| ProductCategory
    Product -->|"COMPONENT_OF (173)"| Product
    ProductCategory -->|"PART_OF (96)"| Industry
    PurchaseOrder -->|"ORDERS (9000)"| Product
    PurchaseOrder -->|"PLACED_BY (9000)"| Company
    PurchaseOrder -->|"PLACED_WITH (9000)"| Company
    Shipment -->|"CARRIED_BY (9782)"| Carrier
    Shipment -->|"CONTAINS (9782)"| Product
    Shipment -->|"DELIVERED_TO (9782)"| Facility
    Shipment -->|"DESTINATION (689)"| Airport
    Shipment -->|"DESTINATION (8922)"| Port
    Shipment -->|"FULFILS (9782)"| PurchaseOrder
    Shipment -->|"IMPACTED_BY (2140)"| Disruption
    Shipment -->|"ORIGIN (689)"| Airport
    Shipment -->|"ORIGIN (8922)"| Port
    Shipment -->|"SHIPPED_FROM (9782)"| Facility
    Shipment -->|"TRANSITS (12326)"| Chokepoint
    TransitMonth -->|"OBSERVED_AT (440)"| Chokepoint
```
<!-- schema:end -->

**14 node labels** — Country, Industry, ProductCategory, Port, Chokepoint,
Airport, Disruption, TransitMonth, Product, Company, Facility, Carrier,
PurchaseOrder, Shipment

**27 edge types** — LOCATED_IN, PART_OF, CONNECTS_TO, DEPENDS_ON, AFFECTED,
OBSERVED_AT, CLASSIFIED_AS, COMPONENT_OF, BASED_IN, SUPPLIES, OPERATED_BY,
SERVED_BY, STOCKS, PRODUCES, CALLS_AT, PLACED_BY, PLACED_WITH, ORDERS, FULFILS,
CONTAINS, CARRIED_BY, SHIPPED_FROM, DELIVERED_TO, ORIGIN, DESTINATION,
TRANSITS, IMPACTED_BY

The paths most questions walk:

```
real        (Port)-[:LOCATED_IN]->(Country)<-[:LOCATED_IN]-(Airport)
real        (ProductCategory)-[:PART_OF]->(Industry)

generated   (Port)-[:CONNECTS_TO]->(Port)              both ports are real
generated   (Country)-[:DEPENDS_ON]->(Port)            both ends are real
generated   (Disruption)-[:AFFECTED]->(Chokepoint)<-[:OBSERVED_AT]-(TransitMonth)
generated   (Company)-[:SUPPLIES]->(Product)-[:COMPONENT_OF]->(Product)
generated   (Shipment)-[:FULFILS]->(PurchaseOrder)-[:PLACED_BY]->(Company)
generated   (Shipment)-[:TRANSITS]->(Chokepoint)
generated   (Shipment)-[:IMPACTED_BY]->(Disruption)
generated   (Shipment)-[:ORIGIN]->(Port)
generated   (Facility)-[:SERVED_BY]->(Port)
```

See [`docs/schema.md`](docs/schema.md) for every property and count.

## Data sources

| Source | Supplies | Terms |
|---|---|---|
| [World Bank](https://data.worldbank.org/indicator/LP.LPI.OVRL.XQ) | Logistics Performance Index, liner connectivity, container traffic | CC BY 4.0 |
| [Natural Earth](https://www.naturalearthdata.com/downloads/10m-cultural-vectors/ports/) | Ports | Public domain |
| [datasets/un-locode](https://github.com/datasets/un-locode) | Each port's country and code | ODC-PDDL, public domain |
| [Wikidata](https://www.wikidata.org) | Chokepoint positions | CC0, public domain |
| [OurAirports](https://ourairports.com/data/) | Airports | Public domain |
| [datasets/country-codes](https://github.com/datasets/country-codes) | Countries | ODC-PDDL, public domain |
| [datasets/harmonized-system](https://github.com/datasets/harmonized-system) | HS product chapters and sections | ODC-PDDL, public domain |

None of this data is committed to the repo. `data/` is git-ignored.

## Query catalog

Nineteen questions, in [`benchmarks/queries.py`](benchmarks/queries.py).
`both` means real places joined to generated activity.

| Id | Layer | Question |
|---|---|---|
| SC01 | both | Suez against the Cape, month by month |
| SC02 | both | Which ports the most economies depend on |
| SC03 | both | Which foreign ports a landlocked economy's trade moves through |
| SC04 | both | A port's longest sea lanes |
| SC05 | both | Shipment value through each chokepoint |
| SC06 | generated | Which buyers a disruption hurt most |
| SC07 | generated | Rerouted against delayed, per disruption |
| SC08 | generated | Finished goods that depend on one raw material |
| SC09 | generated | Products with the narrowest supply base |
| SC10 | both | Stock below safety level behind disrupted ports |
| SC11 | generated | Carrier on-time performance |
| SC12 | both | Suppliers in economies with weak logistics scores |
| SC13 | both | Shipments at sea exposed to a disruption in force |
| SC14 | both | How much of the graph is real |
| SC15 | real | Logistics performance, ports and airports by economy |
| SC16 | real | How traded goods are classified |
| SC17 | both | Where to divert when a port goes down |
| SC18 | generated | Which lanes a chokepoint closure would strand |
| SC19 | generated | What going round costs |

**Every answer is checked.** Each query is written a second time in plain
Python, and the two must agree on the rows, their order, and which rows a
`LIMIT` kept.

```bash
python -m benchmarks.run             # run, time and check all nineteen
```

## MCP server

```bash
python -m mcp_server.server --list-tools                   # 18 tools; needs no engine
python -m mcp_server.server                                # embedded
SUPPLYCHAIN_KG_URL=http://127.0.0.1:8080 python -m mcp_server.server
```

Every tool returns its `layer` with the answer, and a sentence saying what that
means, so an agent can tell a real finding from a generated one.

## Structure

```
etl/
  download_data.py   fetch the public sources
  real_layer.py      public data -> nodes and edges
  generate.py        the generated lanes, disruptions and supply chain
  loader.py          build, check, load, verify
schema/              the schema, indexes and invariants
benchmarks/          the query catalog, its Python reference, the runner
mcp_server/          the MCP server
demo/                the narrated demo
docs/                schema, data provenance, engine notes
tests/               pytest, on made-up fixture data
```

## Documentation

| Document | What it covers |
|---|---|
| [`DATASET_CARD.md`](DATASET_CARD.md) | The dataset in one page: contents, terms, intended use, limits |
| [`docs/ontology.md`](docs/ontology.md) | The classes, the relations between them, and the rules that always hold |
| [`docs/taxonomy.md`](docs/taxonomy.md) | The hierarchies, every coded value, and the id patterns |
| [`docs/schema.md`](docs/schema.md) | Every property and count |
| [`docs/standards.md`](docs/standards.md) | The external standards used: country, port, airport and product codes, units, dates |
| [`docs/coding-standards.md`](docs/coding-standards.md) | How code, queries, data and documents are written here |
| [`docs/data-provenance.md`](docs/data-provenance.md) | Sources, terms of use, and what is generated |
| [`docs/engine-notes.md`](docs/engine-notes.md) | Engine behaviour and load times |

## Known limits

- **The real layer has no traffic, trade or events.** Any such figure in the
  graph is generated.
- **The port list is partial and some names are dated.** Natural Earth lists
  1,081 ports chosen for a map. Busan and Jebel Ali are absent; Mumbai appears
  as Bombay.
- **A port's country is inferred** from the nearest UN/LOCODE location.
- **Chokepoint routing is rule-based.** It is right for Suez, Panama and Hormuz
  and approximate elsewhere.
- **No road or rail network.** Inland legs are an invented distance.
- **Company names are coined and unchecked** against real company names.
- **The full graph takes over three minutes to load** into the embedded
  engine. Use `--scale` for a quicker one.

Details are in [`docs/data-provenance.md`](docs/data-provenance.md) and
[`docs/engine-notes.md`](docs/engine-notes.md).

## License

Apache 2.0 for the code. The data is not covered by this licence: each source
keeps its publisher's terms.
