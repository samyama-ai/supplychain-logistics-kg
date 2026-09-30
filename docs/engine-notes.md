# Engine notes

What was observed about the Samyama engine while building this graph, and what
was not tested.

**Engine used:** the `samyama` Python package, version 1.9.0, embedded, on
macOS x86_64. Observed 2026-09-29.

## Known v1.7.0 defects: none reproduced on 1.9.0

`interconnect-ip-kg/docs/engine-notes.md` lists behaviours of v1.7.0 that
returned wrong answers or failed to parse. Each was tried here. **All of them
behaved correctly**, and each result was compared with an answer computed in
Python.

| v1.7.0 behaviour | On 1.9.0 |
|---|---|
| `ORDER BY` on an alias introduced in the same `RETURN` was ignored | Sorts correctly, ascending and descending |
| A second `MATCH` with the shared variable in trailing position returned a cartesian product | Joins correctly: 8,799 rows, matching Python |
| `NOT (pattern)` was a parse error | Parses and returns the right rows |
| `OPTIONAL MATCH … count = 0` anti-join dropped the rows it was looking for | Returns the right rows |
| `nodes(path)` unwound to integer ids, so properties read as null | Unwinds to nodes; properties read correctly |
| Single-quoted strings were a parse error | Parse |
| `CREATE CONSTRAINT … IS UNIQUE` was a parse error | Parses |

**Limits of this test.** These seven were run on an earlier test fixture graph
of about 1,300 nodes. The v1.7.0 notes record that one defect appeared only at
full scale, so a pass at this size is weaker evidence than it looks. What *was*
checked at full scale, 23,336 nodes, is the 16-query catalog: every answer
agrees with its Python reference (`python -m benchmarks.run`).

**Not tested:** whether the `graph` parameter isolates tenants (samyama-graph
issue 15). This repo assumes it does not. Give this graph a server of its own,
and never pass `--reset` to a server holding another graph.

## What this repo does as a result

- The query catalog keeps the defensive v1.7.0 style: double quotes, sorting
  through a `WITH`, shared variable leading. It is no longer required. It is
  kept so the catalog also runs on an older server.
- Every catalog query has a second implementation in plain Python
  (`benchmarks/reference.py`), and the tests compare the two. This does not
  depend on any particular defect: it catches a wrong answer whatever caused it.
- The schema creates indexes, not uniqueness constraints. Unique ids are
  enforced by the loader before anything is sent.

## Load performance

Measured on the full graph, 23,336 nodes and 133,289 edges: built, loaded and
verified in 184 seconds. At `--scale 0.2` it takes under a minute.

Nodes load in about 3 seconds. Edges take the rest, and the cost is per
statement rather than per lookup. Measured on samples of 1,000 to 2,000 edges,
on an earlier version of this graph of similar size:

| Edges per statement | Time per edge |
|---:|---:|
| 5 | 25.8 ms |
| 25 | 5.4 ms |
| 100 | 1.6 ms |
| 250 | 1.1 ms |
| 500 | 1.3 ms |
| 1,000 | 2.0 ms |

The loader uses 250.

The index is being used: `EXPLAIN` shows an `IndexScan` on `id` for each
endpoint. But matching two indexed nodes in one statement,
`MATCH (a:Shipment), (b:Carrier) WHERE a.id = … AND b.id = …`, took 6.6 ms,
against 0.05 ms to match one. The plan joins the two index scans with a
`CartesianProduct`. That gap, not the lookup, is where the load time goes. It
has not been reported upstream.

## Query performance

Every catalog query returns in under 25 ms on the full graph, most in under
10 ms.
