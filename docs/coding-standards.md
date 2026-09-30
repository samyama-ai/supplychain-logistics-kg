# Coding standards

How code, queries, data and documents are written in this repo.

Most rules below are enforced by a linter or a test, and say which. A rule
marked *by review* has no check behind it.

## Before you push

```bash
ruff check .
pytest
```

Both must pass. `pytest` needs no download and no running server.

## Python

| Rule | Enforced by |
|---|---|
| Python 3.10 or later | `pyproject.toml` |
| Lines are at most 100 characters | ruff `E501` |
| Imports are sorted, standard library first | ruff `I` |
| No unused imports or variables | ruff `F` |
| No mutable default arguments | ruff `B` |
| Every module starts `from __future__ import annotations` | by review |
| Every module has a docstring that says what it is for | by review |

The ruff rule sets are `E`, `F`, `W`, `B` and `I`.

### Comments and docstrings

Say **why**, not what. A comment earns its place by recording something the
code cannot: a measurement, a trap, a decision.

```python
# Good: records a measurement nobody could guess.
# The batch size is measured, not guessed: 250 edges per statement loads at
# about 1.1 ms an edge, against 1.6 ms at 100.

# Not needed: repeats the code.
# Loop over the ports.
```

## Naming

| Thing | Style | Example |
|---|---|---|
| Node label | `PascalCase`, singular | `PurchaseOrder` |
| Edge type | `UPPER_SNAKE_CASE`, a verb phrase read from source to target | `DELIVERED_TO` |
| Property | `snake_case` | `depart_date` |
| Property with a unit | ends with the unit | `distance_km`, `value_usd`, `delay_days` |
| Property holding a year | ends `_year` | `lpi_overall_year` |
| Node id | `prefix:value`, lower-case prefix | `country:AUT` |
| Coded value | `snake_case` text | `in_transit` |
| Query id | `SC` and two digits | `SC07` |
| Python function, variable | `snake_case` | `build_ports` |
| Python constant | `UPPER_SNAKE_CASE` | `SEA_KM_PER_DAY` |

A query's column names follow the property rules, so a column holding millions
of dollars is `value_usd_million`, not `value`.

## Building nodes and edges

| Rule | Enforced by |
|---|---|
| Every node is made by `helpers.node()` and every edge by `helpers.edge()` | by review |
| Both require `provenance`; neither has a default | `node()` and `edge()` raise |
| A real node carries its dataset's URL as `source` | `node()` raises |
| A generated node carries `source = "generated"` | `node()` raises |
| Ids are unique across the graph | `check_integrity` |
| Every edge endpoint exists | `check_integrity` |
| A missing value is left off, not written as null, zero or an empty string | `props_map` drops nulls; tests |

The last rule matters most for scores. A country with no Logistics Performance
Index has no `lpi_overall` property. A zero would rank it as the worst in the
world.

## Real data

| Rule | Enforced by |
|---|---|
| A source's licence must be public domain or CC BY 4.0 | test |
| Every source is listed in `SOURCES` and in `docs/data-provenance.md` | test |
| Nothing downloaded is committed; `data/` is git-ignored | test |
| Values are kept as published. Names are not corrected or modernised. | by review |
| A row that cannot be joined is dropped **and counted**, never patched | tests |
| A value that was inferred says so, and says how | by review |

The port's country is the example of the last rule. It is inferred, so the
node records where it came from (`country_source`) and how far away the match
was (`country_match_km`).

## Generated data

| Rule | Enforced by |
|---|---|
| The same seed and scale give the same graph, byte for byte | test |
| Randomness comes from `helpers.seeded()`, never the `random` module directly | by review |
| No generated value depends on today's date. `AS_OF` is a constant. | by review |
| Collections are sorted before they are sampled or looped over | by review |
| Company and carrier names are coined, not taken from real firms | by review |
| Every disruption is named `Scenario: …` | test |
| A total is counted from the records it summarises, not generated beside them | test |
| The generator does not change the real layer | test |

Sorting before sampling is what keeps the graph reproducible. A Python `set`
has no fixed order, so sampling from one gives a different graph on each run.

## Cypher

| Rule | Reason |
|---|---|
| String literals use double quotes | Single quotes did not parse on Samyama v1.7.0 |
| Project through `WITH`, then sort on the alias it made | Sorting on an alias made in the same `RETURN` was ignored on v1.7.0 |
| A second `MATCH` leads with the variable it shares with the first | A trailing shared variable was not joined on v1.7.0 |
| Under a `LIMIT`, the `ORDER BY` ends with a column that breaks ties | Without one, rows that tie come back in any order and the `LIMIT` cuts at random |
| No query returns a null | A blank cell reads as a fault. Filter it or say what is absent. |
| Values reach a query through `render()`, never by string formatting | `render()` escapes them |

The first three are no longer needed on the engine used here, version 1.9.0.
They are kept so the catalog also runs on an older server.

Statements the loader sends are built by `helpers.cypher_literal` and
`helpers.props_map`. Do not build a literal by hand.

## Queries

A query is in the catalog only when all of these are true:

| Rule | Enforced by |
|---|---|
| It has `id`, `title`, `question`, `why_graph`, `layer`, `params` and `cypher` | test |
| Every `$name` in the Cypher has a default in `params`, and the reverse | test |
| It uses only labels and edge types the schema declares | test |
| A query marked `real` touches no generated label | test |
| It has a second implementation in `benchmarks/reference.py` | test |
| The two agree on the test data, including under a `LIMIT` | test |
| It returns at least one row on the test data and on the full graph | test |

The reference is written from the question, not from the Cypher, so that a
mistake in one is not copied into the other.

The MCP server exposes catalog queries only. It does not contain Cypher of its
own, with one exception, `list_disruptions`, which is a plain listing.

## Tests

| Rule |
|---|
| Tests run on made-up data in `tests/fixture_data.py`, never on a download |
| Test data is invented. No row from any publisher is copied into the repo. |
| A test that needs the engine skips itself where `samyama` is not installed |
| A test that needs the real download skips itself where `data/raw/` is absent |
| A check that can only pass is not a test. Each checker has tests that prove it can fail. |
| Do not assert a wall-clock time |

## Documents

| Rule | Enforced by |
|---|---|
| A number quoted in a document comes from a build, not from memory | tests compare them |
| Labels and edge types are listed in the same order everywhere | test |
| A document describes the repo as it is, not how it got there | by review |
| A generated figure shown to a reader is labelled as generated | by review |
| A limit is stated next to the claim it limits | by review |

When a count changes, the tests name every document that still has the old one.

## Changing the schema

A label, edge type or coded value is declared in several places. Change all of
them in one commit. The tests fail until they agree.

| Change | Files |
|---|---|
| Label or edge type | the schema file, `etl/loader.py`, `README.md`, `DATASET_CARD.md`, `docs/schema.md`, `docs/ontology.md` |
| Coded value | `docs/taxonomy.md` |
| Source | `etl/download_data.py`, `docs/data-provenance.md`, `DATASET_CARD.md`, `tests/fixture_data.py` |
| Query | `benchmarks/queries.py`, `benchmarks/reference.py`, the table in `README.md` |

## Safety

| Rule |
|---|
| Never pass `--reset` to a server that holds another graph. It deletes everything on that server. |
| Give this graph a server of its own. Do not rely on a tenant or graph name to separate it from another. |
| No secret, key or token belongs in this repo. No source needs one. |
