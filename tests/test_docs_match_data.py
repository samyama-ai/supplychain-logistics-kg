"""The schema is written down in several places; this pins them together.

The schema file declares the labels twice -- in its header and as one
`CREATE INDEX` per label -- the loader declares them again, the README lists
them, and the generator is what actually produces them. Nothing connected
these, which is how a label comes to be loaded but missing from the document
that describes it.

The first half parses prose and code and needs no data. The second half checks
the COUNTS quoted in the documents against a real build, and skips when
data/raw/ has not been downloaded.
"""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import pytest

from benchmarks.queries import QUERIES
from etl import download_data, loader

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = ROOT / "schema" / "supplychain_logistics_kg.cypher"
README = ROOT / "README.md"
SCHEMA_DOC = ROOT / "docs" / "schema.md"
PROVENANCE = ROOT / "docs" / "data-provenance.md"


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def declared_in_header(heading: str) -> list[str]:
    """A `// <heading> (n): A, B, C` block, which wraps over several lines."""
    match = re.search(rf"^// {heading} \(\d+\):(.*?)^//\s*$", text(SCHEMA),
                      re.DOTALL | re.MULTILINE)
    assert match, f"no `// {heading} (n):` block in {SCHEMA.name}"
    body = re.sub(r"^//", "", match.group(1), flags=re.MULTILINE)
    return [name.strip() for name in body.split(",") if name.strip()]


def declared_count(heading: str) -> int:
    match = re.search(rf"^// {heading} \((\d+)\):", text(SCHEMA), re.MULTILINE)
    assert match, f"no count in the `// {heading} (n):` header"
    return int(match.group(1))


def shapes() -> list[tuple[str, str, str]]:
    """(source label, edge type, target label) from the `// (:A)-[:E]->(:B)` lines."""
    return re.findall(r"^// \(:(\w+)\)-\[:(\w+)[^\]]*\]->\(:(\w+)\)", text(SCHEMA),
                      re.MULTILINE)


def readme_list(heading: str) -> list[str]:
    match = re.search(rf"\*\*\d+ {heading}\*\* — (.*?)\n\n", text(README), re.DOTALL)
    assert match, f"no `**n {heading}**` list in the README"
    return [name.strip() for name in match.group(1).replace("\n", " ").split(",")]


def number(value: str) -> int:
    return int(value.replace(",", ""))


# --------------------------------------------------------------------------
# the schema file must agree with itself, the loader and the README
# --------------------------------------------------------------------------

def test_header_counts_match_the_lists():
    for heading in ("Node labels", "Edge types"):
        names = declared_in_header(heading)
        assert len(names) == declared_count(heading), (heading, len(names))
        assert len(set(names)) == len(names), f"duplicate in {heading}"


def test_every_declared_label_has_an_id_index():
    indexed = re.findall(r"^CREATE INDEX ON :(\w+)\(id\);", text(SCHEMA), re.MULTILINE)
    assert sorted(indexed) == sorted(declared_in_header("Node labels"))


def test_every_indexed_property_is_on_a_declared_label():
    labels = set(declared_in_header("Node labels"))
    for label, _prop in re.findall(r"^CREATE INDEX ON :(\w+)\((\w+)\);", text(SCHEMA),
                                   re.MULTILINE):
        assert label in labels, label


def test_loader_labels_match_the_schema_header():
    assert loader.NODE_LABELS == declared_in_header("Node labels")


def test_every_declared_edge_has_a_documented_shape():
    assert {edge for _, edge, _ in shapes()} == set(declared_in_header("Edge types"))


def test_every_shape_joins_declared_labels():
    labels = set(declared_in_header("Node labels"))
    for src, edge, dst in shapes():
        assert src in labels and dst in labels, (src, edge, dst)


def test_the_readme_lists_the_same_schema():
    assert readme_list("node labels") == declared_in_header("Node labels")
    assert readme_list("edge types") == declared_in_header("Edge types")


def test_the_build_produces_exactly_the_declared_schema(full_graph):
    """Not a subset: a declared edge the generator never draws is a promise the
    graph does not keep."""
    nodes, edges, _ = full_graph
    assert {n["_label"] for n in nodes} == set(declared_in_header("Node labels"))
    assert {e["_type"] for e in edges} == set(declared_in_header("Edge types"))


def test_every_edge_built_has_a_documented_shape(full_graph):
    nodes, edges, _ = full_graph
    label = {n["id"]: n["_label"] for n in nodes}
    built = {(label[e["src"]], e["_type"], label[e["dst"]]) for e in edges}
    assert built <= set(shapes()), sorted(built - set(shapes()))


def test_the_real_shapes_in_the_schema_are_the_ones_the_loader_allows():
    real_section = text(SCHEMA).split("// --- Real edges")[1].split("// --- Generated")[0]
    documented = set(re.findall(r"^// \(:(\w+)\)-\[:(\w+)", real_section, re.MULTILINE))
    assert {(edge, label) for label, edge in documented} == loader.REAL_EDGES


def test_only_real_shaped_edges_are_stamped_real(full_graph):
    nodes, edges, _ = full_graph
    label = {n["id"]: n["_label"] for n in nodes}
    for e in edges:
        shaped = (e["_type"], label[e["src"]]) in loader.REAL_EDGES
        assert (e["provenance"] == "real") == shaped, (e["_type"], e["src"])


# --------------------------------------------------------------------------
# sources
# --------------------------------------------------------------------------

def test_every_source_is_in_the_provenance_document():
    section = text(PROVENANCE).split("\n## Sources\n")[1].split("\n## ")[0]
    documented = re.findall(r"^\| `(\w+)` \|", section, re.MULTILINE)
    assert sorted(documented) == sorted(download_data.SOURCES)


def test_every_source_states_its_terms():
    for key, src in download_data.SOURCES.items():
        for field in ("title", "publisher", "url", "page", "licence", "citation", "file"):
            assert src.get(field), f"{key} has no {field}"
        assert src["kind"] in download_data.FETCHERS, key


def test_every_source_allows_any_use():
    """This graph is built to be shown in public. A source with a restriction
    on use -- IMF PortWatch was one -- may not be added."""
    for key, src in download_data.SOURCES.items():
        assert src["licence"] in download_data.ALLOWED_LICENCES, (key, src["licence"])


def test_no_restricted_source_has_crept_back_in():
    """No code path may reach the services that were removed. Naming PortWatch
    in a comment, to say it was removed, is fine; fetching from it is not."""
    banned = ("imf.org", "arcgis", "gdacs")
    for folder in ("etl", "benchmarks", "mcp_server", "demo"):
        for path in sorted((ROOT / folder).glob("*.py")):
            lowered = text(path).lower()
            for word in banned:
                assert word not in lowered, f"{word} appears in {folder}/{path.name}"


def test_the_only_attribution_owed_is_stated():
    assert "World Bank" in text(README)
    assert "CC BY 4.0" in text(PROVENANCE)


def test_no_downloaded_data_is_tracked():
    ignored = text(ROOT / ".gitignore")
    assert re.search(r"^/data/$", ignored, re.MULTILINE)


# --------------------------------------------------------------------------
# the query catalog
# --------------------------------------------------------------------------

def test_the_readme_lists_every_query_with_its_layer():
    listed = dict(re.findall(r"^\| (SC\d\d) \| (\w+) \|", text(README), re.MULTILINE))
    shown = {"real": "real", "both": "both", "synthetic": "generated"}
    assert listed == {q["id"]: shown[q["layer"]] for q in QUERIES}


def test_catalog_entries_are_well_formed():
    ids = [q["id"] for q in QUERIES]
    assert len(set(ids)) == len(ids)
    for q in QUERIES:
        for field in ("title", "question", "why_graph", "cypher"):
            assert q[field].strip(), (q["id"], field)
        assert q["layer"] in ("real", "synthetic", "both"), q["id"]
        used = set(re.findall(r"\$([a-z_][a-z0-9_]*)", q["cypher"]))
        assert used == set(q["params"]), (q["id"], used, set(q["params"]))


def test_queries_only_use_declared_labels_and_edges():
    labels = set(declared_in_header("Node labels"))
    edges = set(declared_in_header("Edge types"))
    for q in QUERIES:
        for label in re.findall(r"\(\w*:(\w+)", q["cypher"]):
            assert label in labels, (q["id"], label)
        for edge in re.findall(r"\[\w*:(\w+)", q["cypher"]):
            assert edge in edges, (q["id"], edge)


def test_a_query_marked_real_touches_no_generated_label():
    """`layer: real` is a claim about the world. It must not rest on anything
    invented."""
    for q in QUERIES:
        if q["layer"] == "real":
            used = set(re.findall(r"\(\w*:(\w+)", q["cypher"]))
            assert used <= set(loader.REAL_LABELS), (q["id"], used)


def test_the_readme_counts_the_mcp_tools():
    import asyncio

    from mcp_server.server import mcp
    tools = asyncio.run(mcp.list_tools())
    assert f"# {len(tools)} tools" in text(README)


# --------------------------------------------------------------------------
# the counts quoted in the documents, against a real build
# --------------------------------------------------------------------------

@pytest.fixture(scope="module")
def real_build():
    if download_data.missing():
        pytest.skip("data/raw/ is not downloaded; run `python -m etl.download_data`")
    nodes, edges, dropped = loader.build("all")
    assert loader.check_integrity(nodes, edges) == []
    return nodes, edges, dropped


def test_headline_counts(real_build):
    nodes, edges, _ = real_build
    real = sum(1 for n in nodes if n["provenance"] == "real")
    real_edges = sum(1 for e in edges if e["provenance"] == "real")
    readme = text(README)
    assert f"**{len(nodes):,} nodes. {len(edges):,} edges." in readme
    assert f"| **Real** | {real:,} | {real_edges:,} |" in readme
    assert (f"| **Generated** | {len(nodes) - real:,} | "
            f"{len(edges) - real_edges:,} |") in readme
    assert f"{len(download_data.SOURCES)} public sources" in readme
    assert f"| Real | {real:,} | {real_edges:,} |" in text(PROVENANCE)
    assert f"{len(nodes):,} nodes and {len(edges):,} edges" in text(
        ROOT / "benchmarks" / "README.md")


def test_label_counts_in_the_schema_document(real_build):
    nodes, _, _ = real_build
    built = Counter(n["_label"] for n in nodes)
    quoted = {label: number(count) for label, count in
              re.findall(r"^\| (\w+) \| ([\d,]+) \| `", text(SCHEMA_DOC), re.MULTILINE)}
    assert quoted == dict(built)


def test_edge_counts_in_the_schema_document(real_build):
    _, edges, _ = real_build
    built = Counter(e["_type"] for e in edges)
    quoted: Counter = Counter()
    for edge, count in re.findall(r"^\| ([A-Z_]+) \| .*? \| ([\d,]+) \|$",
                                  text(SCHEMA_DOC), re.MULTILINE):
        quoted[edge] += number(count)       # LOCATED_IN is listed once per layer
    assert dict(quoted) == dict(built)


def test_dropped_rows_in_the_provenance_document(real_build):
    _, _, dropped = real_build
    doc = text(PROVENANCE)
    for reason, count in dropped.items():
        assert f"| `{reason}` | {count:,} |" in doc, reason
    assert len(re.findall(r"^\| `\w+_dropped_\w+` \|", doc, re.MULTILINE)) == len(dropped)


def test_every_query_has_an_answer_on_the_full_graph(real_build):
    """A default that names something the real data lacks returns nothing, and
    nothing agrees with its reference trivially. Checked here, without an
    engine, from the reference."""
    from benchmarks.reference import REFERENCES, Graph
    nodes, edges, _ = real_build
    graph = Graph(nodes, edges)
    for q in QUERIES:
        rows, _ = REFERENCES[q["id"]](graph, **q["params"])
        assert rows, f"{q['id']} has no answer on the full graph with its defaults"


def test_anchor_economies_have_trade_at_demo_scale():
    """The demo runs at a fifth of full size and asks the landlocked question
    of Austria. It must have an answer there, not only at full size."""
    if download_data.missing():
        pytest.skip("data/raw/ is not downloaded")
    from benchmarks.reference import REFERENCES, Graph
    from demo.demo import DEFAULT_SCALE, STORY
    nodes, edges, _ = loader.build("all", scale=DEFAULT_SCALE)
    graph = Graph(nodes, edges)
    by_id = {q["id"]: q for q in QUERIES}
    for query_id, _lead, _rows in STORY:
        rows, _ = REFERENCES[query_id](graph, **by_id[query_id]["params"])
        assert rows, f"{query_id} has no answer at demo scale {DEFAULT_SCALE}"


# --------------------------------------------------------------------------
# the dataset card
# --------------------------------------------------------------------------

CARD = ROOT / "DATASET_CARD.md"


def test_the_card_lists_the_same_schema_and_sources():
    card = text(CARD)
    for heading, names in (("node labels", declared_in_header("Node labels")),
                           ("edge types", declared_in_header("Edge types"))):
        match = re.search(rf"\*\*{len(names)} {heading}\*\* -- (.*?)\n\n", card, re.DOTALL)
        assert match, f"the card has no `**{len(names)} {heading}**` list"
        assert [n.strip() for n in match.group(1).replace("\n", " ").split(",")] == names
    assert f"{len(download_data.SOURCES)} public sources" in card
    for src in download_data.SOURCES.values():
        assert src["page"] in card, src["page"]
    assert "license: other" in card and "World Bank" in card


def test_the_card_counts_match_a_fresh_build(real_build):
    nodes, edges, dropped = real_build
    card = text(CARD)
    real = sum(1 for n in nodes if n["provenance"] == "real")
    real_edges = sum(1 for e in edges if e["provenance"] == "real")
    assert f"**{len(nodes):,} nodes. {len(edges):,} edges." in card
    assert f"| Real | {real:,} | {real_edges:,} |" in card
    assert f"| Generated | {len(nodes) - real:,} | {len(edges) - real_edges:,} |" in card
    assert f"**{100 * real / len(nodes):.1f}% of nodes are real.**" in card
    quoted = {label: (number(count), layer) for label, count, layer in
              re.findall(r"^\| (\w+) \| ([\d,]+) \| (real|generated) \|$", card,
                         re.MULTILINE)}
    built = Counter(n["_label"] for n in nodes)
    assert {k: v[0] for k, v in quoted.items()} == dict(built)
    for label, (_, layer) in quoted.items():
        assert (layer == "real") == (label in loader.REAL_LABELS), label
    gone = (dropped["ports_dropped_no_country_within_50km"],
            dropped["ports_dropped_listed_twice"])
    assert (f"**{sum(gone)} ports are left out**: {gone[0]} with no location near "
            f"enough to give a\n  country, {gone[1]} listed twice.") in card
    assert f"- {len(QUERIES)} catalog queries" in card


# --------------------------------------------------------------------------
# the demo
# --------------------------------------------------------------------------

def test_the_demo_runs_ten_distinct_catalog_queries():
    from demo.demo import STORY
    ids = [query_id for query_id, _lead, _rows in STORY]
    assert len(ids) == 10 and len(set(ids)) == 10
    assert set(ids) <= {q["id"] for q in QUERIES}


def test_the_demo_readme_lists_the_story_in_order():
    from demo.demo import STORY
    shown = {"real": "real", "both": "both", "synthetic": "generated"}
    by_id = {q["id"]: q for q in QUERIES}
    listed = re.findall(r"^\| (\d+) \| (SC\d\d) \| (\w+) \|", text(ROOT / "demo" / "README.md"),
                        re.MULTILINE)
    assert listed == [(str(step), query_id, shown[by_id[query_id]["layer"]])
                      for step, (query_id, _lead, _rows) in enumerate(STORY, start=1)]


def test_the_written_queries_are_the_ones_the_demo_runs(tmp_path):
    """demo/queries.cypher is what a viewer is pointed to for the full text. If
    it is stale, the screen and the file show different queries."""
    from demo.demo import CYPHER_PATH, write_cypher
    fresh = write_cypher(tmp_path / "queries.cypher").read_text(encoding="utf-8")
    assert CYPHER_PATH.read_text(encoding="utf-8") == fresh


def test_the_recording_is_in_place_and_shown():
    demo = ROOT / "demo"
    for name in ("supplychain-logistics-kg.gif", "supplychain-logistics-kg.cast"):
        assert (demo / name).stat().st_size > 1000, name
    assert "demo/supplychain-logistics-kg.gif" in text(README)
    header = (demo / "supplychain-logistics-kg.gif").read_bytes()[:10]
    assert header[:6] in (b"GIF87a", b"GIF89a")
    width = int.from_bytes(header[6:8], "little")
    height = int.from_bytes(header[8:10], "little")
    assert f"{width} by {height} pixels" in text(demo / "README.md")
    assert height > 3 * width, "the recording is long form: one tall report"


def test_the_recording_shows_every_query_and_the_credits():
    """Read from the cast, which is text. A recording made before a query was
    added, or with the credits cut, fails here."""
    import json

    from demo.demo import SOURCES_LINE, STORY
    lines = (ROOT / "demo" / "supplychain-logistics-kg.cast").read_text(
        encoding="utf-8").splitlines()
    shown = "".join(json.loads(line)[2] for line in lines[1:] if line.startswith("["))
    shown = re.sub(r"\x1b\[[0-9;]*m", "", shown)
    by_id = {q["id"]: q for q in QUERIES}
    for query_id, _lead, _rows in STORY:
        assert by_id[query_id]["title"] in shown, query_id
    for credit in ("World Bank (CC BY 4.0)", "Natural Earth", "OurAirports"):
        assert credit in SOURCES_LINE and credit in shown, credit
    assert "Disruptions are scenarios, not" in shown
    counts = [int(n) for n in re.findall(r"\u2192 (\d+) row\(s\) in", shown)]
    assert len(counts) == len(STORY) and all(counts), counts


def test_the_recording_holds_its_last_frame():
    script = text(ROOT / "demo" / "record.sh")
    assert 'HOLD="${GIF_HOLD:-14}"' in script
    assert '--last-frame-duration "$HOLD"' in script
    assert "held for 14 seconds" in text(ROOT / "demo" / "README.md")
