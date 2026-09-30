# Demo

![Supply chain and logistics demo](supplychain-logistics-kg.gif)

Ten queries, one story: a chokepoint is disrupted. Which way did shipments go,
which ports does the network lean on, and what did it do to the orders?

| # | Query | Layer | Question |
|---:|---|---|---|
| 1 | SC14 | both | What is this graph made of? |
| 2 | SC15 | real | Which economies score highest on logistics, and how many ports and airports has each? |
| 3 | SC04 | both | Where do Singapore's longest sea lanes lead? |
| 4 | SC05 | both | How much value passes each chokepoint? |
| 5 | SC01 | both | Suez against the Cape, month by month |
| 6 | SC07 | generated | What did each disruption do to the shipments it caught? |
| 7 | SC06 | generated | Which buyers took the most damage? |
| 8 | SC03 | both | Austria has no coast. Which ports does it depend on? |
| 9 | SC08 | generated | Which finished goods hang on lithium carbonate? |
| 10 | SC13 | both | What is exposed right now? |

`both` means real places joined to generated activity. Only query 2 is a
statement about the real world.

The ten queries in full are in [`queries.cypher`](queries.cypher). On screen, a
query longer than four lines is cut short and ends with an ellipsis.

## Run it

```bash
python -m etl.download_data          # once
python -m demo.demo                  # embedded engine, about 45 seconds to load
python -m demo.demo --scale 1.0      # the full graph
python -m demo.demo --url http://127.0.0.1:8081 --graph supplychain-logistics
python -m demo.demo --long --url http://127.0.0.1:8081 --graph supplychain-logistics
python -m demo.demo --slides         # one query per screen
python -m demo.demo --no-pause       # no pacing
```

Every number is read from the graph at run time, including the counts on the
title card.

## The recording

Long form: the whole report on one tall screen, with nothing scrolling off. The
layout and the recording settings are those of the case studies in
`samyama-graph/case_studies`, so this GIF reads like theirs.

| File | |
|---|---|
| `supplychain-logistics-kg.gif` | 1105 by 4385 pixels, 55 seconds, 708 KB |
| `supplychain-logistics-kg.cast` | The asciinema recording the GIF was rendered from |
| `record.sh` | Records and renders both |

The finished report is held for 14 seconds before the GIF starts again.

Recorded on 2026-09-29 against the full graph, 23,336 nodes and 133,289 edges,
on a Samyama v1.7.1 server.

One thing is added to the case-study layout. After each title is a tag:
`real data`, `generated data`, or `real places, generated activity`. Most of
this graph is generated, and a viewer of a looping GIF has no other way to
tell. The closing lines say that company names are coined and disruptions are
scenarios. Keep both in any copy that is shared.

### Record it again

With a server that holds the graph:

```bash
demo/record.sh                                   # http://127.0.0.1:8081, supplychain-logistics
demo/record.sh http://127.0.0.1:8090 default     # another server or graph
GIF_HOLD=20 demo/record.sh                       # a longer hold at the end
DEMO_PACE=1.5 demo/record.sh                     # slower, for more reading time
```

The height of the recording is measured from the demo's own output, so adding a
query cannot push the first one off the top.
