# Benchmarks

Nineteen questions, each answered twice.

| File | |
|---|---|
| `queries.py` | The catalog: the question, why it suits a graph, the Cypher, its parameters |
| `reference.py` | Each query again in plain Python, and `check()`, which compares the two |
| `run.py` | Runs, times and checks the catalog |

```bash
python -m benchmarks.run                     # full graph, embedded engine
python -m benchmarks.run --scale 0.1         # smaller generated layer
python -m benchmarks.run --query SC06 --show 10
python -m benchmarks.run --url http://127.0.0.1:8080
```

The command exits non-zero if any answer disagrees with its reference.

## Why every query has a reference

A query that runs has not been shown to be right. `check()` tests four things,
because each can fail on its own:

1. the number of rows;
2. that every row is one the reference also produced;
3. that the rows are in the promised order;
4. under a `LIMIT`, that they are the top rows and not just any correct ones.

Rows that sort equal may come back in either order.

## Adding a query

1. Add an entry to `QUERIES` in `queries.py`, with `layer` and default `params`.
2. Add its reference to `reference.py`, written from the question, not from the
   Cypher.
3. If the defaults name something the test fixture lacks, add an override to
   `FIXTURE_PARAMS` in `tests/test_query_answers.py`.
4. Run `pytest`. A query with no reference, or one that returns nothing on the
   fixture, fails.

## Results

Full graph, 23,368 nodes and 134,149 edges, embedded engine, macOS x86_64,
`samyama` 1.9.0. Fastest of five runs, measured 2026-09-29. Every answer agreed
with its reference.

| Id | Layer | Rows | ms |
|---|---|---:|---:|
| SC01 | both | 12 | 1.0 |
| SC02 | both | 10 | 5.4 |
| SC03 | both | 4 | 0.6 |
| SC04 | both | 8 | 0.6 |
| SC05 | both | 10 | 12.1 |
| SC06 | synthetic | 10 | 19.0 |
| SC07 | synthetic | 4 | 4.3 |
| SC08 | synthetic | 3 | 0.7 |
| SC09 | synthetic | 10 | 3.2 |
| SC10 | both | 4 | 1.0 |
| SC11 | synthetic | 10 | 21.5 |
| SC12 | both | 10 | 1.2 |
| SC13 | both | 3 | 5.6 |
| SC14 | both | 2 | 20.9 |
| SC15 | real | 10 | 4.4 |
| SC16 | real | 8 | 0.7 |

One machine, one run of the suite. Treat these as an order of magnitude, not a
benchmark result. See `docs/engine-notes.md` for load times.
