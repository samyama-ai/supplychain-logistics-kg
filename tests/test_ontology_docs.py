"""The ontology, taxonomy and standards documents, checked against the graph.

These documents make claims that are easy to get wrong and hard to notice:
that a property takes five values, that every shipment has exactly one
carrier, that an id looks a certain way. Each claim here is read out of the
document and tested against a real build, so the documents cannot drift from
the data they describe.

The checks that need the real download skip themselves where data/raw/ is
absent. The rest run on the made-up fixture.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from pathlib import Path

import pytest

from etl import download_data, loader
from etl.generate import SEA_LEGS, World

ROOT = Path(__file__).resolve().parent.parent
ONTOLOGY = ROOT / "docs" / "ontology.md"
TAXONOMY = ROOT / "docs" / "taxonomy.md"
STANDARDS = ROOT / "docs" / "standards.md"
CODING = ROOT / "docs" / "coding-standards.md"
SCHEMA = ROOT / "schema" / "supplychain_logistics_kg.cypher"


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def number(value: str) -> int:
    return int(value.replace(",", ""))


@pytest.fixture(scope="module")
def built():
    if download_data.missing():
        pytest.skip("data/raw/ is not downloaded; run `python -m etl.download_data`")
    nodes, edges, _ = loader.build("all")
    return nodes, edges


def relations() -> list[tuple[str, list[str], list[str], str]]:
    """(relation, domain labels, range labels, cardinality) from the ontology."""
    rows = re.findall(r"^\| ([A-Z_]+) \| ([\w, ]+) \| ([\w, ]+) \| ([\d.*]+) \|",
                      text(ONTOLOGY), re.MULTILINE)
    return [(rel, [d.strip() for d in dom.split(",")],
             [r.strip() for r in rng.split(",")], card)
            for rel, dom, rng, card in rows]


def vocabularies() -> dict[str, list[str]]:
    """`Label.property` -> the values listed under its heading in the taxonomy."""
    section = text(TAXONOMY).split("## Controlled vocabularies")[1].split("\n## ")[0]
    out = {}
    for block in section.split("\n### ")[1:]:
        heading = block.splitlines()[0].strip()
        out[heading] = re.findall(r"^\| `([^`]+)` \|", block, re.MULTILINE)
    return out


# --------------------------------------------------------------------------
# ontology
# --------------------------------------------------------------------------

def test_the_ontology_names_every_class():
    classes = re.findall(r"^\| \*\*(\w+)\*\* \|", text(ONTOLOGY), re.MULTILINE)
    assert sorted(classes) == sorted(loader.NODE_LABELS)


def test_the_ontology_has_the_same_relations_as_the_schema():
    shapes = set(re.findall(r"^// \(:(\w+)\)-\[:(\w+)[^\]]*\]->\(:(\w+)\)",
                            text(SCHEMA), re.MULTILINE))
    documented = {(d, rel, r) for rel, dom, rng, _ in relations() for d in dom for r in rng}
    assert documented == shapes


def test_the_ontology_marks_the_same_relations_real_as_the_loader():
    real = text(ONTOLOGY).split("### Real\n")[1].split("\n### ")[0]
    rows = re.findall(r"^\| ([A-Z_]+) \| ([\w, ]+) \|", real, re.MULTILINE)
    documented = {(rel, d.strip()) for rel, dom in rows for d in dom.split(",")}
    assert documented == loader.REAL_EDGES


def test_cardinalities_hold(built):
    """`1` means exactly one, for every node of the domain. Not most of them."""
    nodes, edges = built
    label = {n["id"]: n["_label"] for n in nodes}
    by_label = Counter(label.values())
    out: dict[tuple[str, str], Counter] = defaultdict(Counter)
    for e in edges:
        out[(e["_type"], label[e["src"]])][e["src"]] += 1
    checked = 0
    for rel, domain, _range, card in relations():
        for source in domain:
            counts = out[(rel, source)]
            if card == "1":
                assert len(counts) == by_label[source], (rel, source, "some have none")
                assert set(counts.values()) == {1}, (rel, source, "some have several")
            elif card == "0..1":
                assert set(counts.values()) <= {1}, (rel, source)
            elif card == "1..*":
                assert len(counts) == by_label[source], (rel, source, "some have none")
            else:
                assert card == "*", (rel, card)
            checked += 1
    assert checked >= 27


def test_a_purchase_order_has_one_or_two_shipments(built):
    nodes, edges = built
    per_order = Counter(e["dst"] for e in edges if e["_type"] == "FULFILS")
    orders = sum(1 for n in nodes if n["_label"] == "PurchaseOrder")
    assert len(per_order) == orders and set(per_order.values()) == {1, 2}


def test_no_class_has_instances_in_both_layers(built):
    nodes, _ = built
    layers = defaultdict(set)
    for n in nodes:
        layers[n["_label"]].add(n["provenance"])
    assert all(len(found) == 1 for found in layers.values()), dict(layers)


def test_a_carrier_never_places_or_receives_an_order(built):
    nodes, edges = built
    label = {n["id"]: n["_label"] for n in nodes}
    for e in edges:
        if e["_type"] in ("PLACED_BY", "PLACED_WITH", "SUPPLIES"):
            other = e["dst"] if e["_type"].startswith("PLACED") else e["src"]
            assert label[other] == "Company", (e["_type"], other)


# --------------------------------------------------------------------------
# taxonomy
# --------------------------------------------------------------------------

def test_every_vocabulary_lists_exactly_the_values_in_the_graph(built):
    nodes, edges = built
    found: dict[str, set] = defaultdict(set)
    for n in nodes:
        found["Node.provenance"].add(n["provenance"])
        for prop, value in n.items():
            if value is not None:
                found[f"{n['_label']}.{prop}"].add(str(value))
    for e in edges:
        for prop, value in e.items():
            found[f"{e['_type']}.{prop}"].add(str(value))
    listed = vocabularies()
    assert len(listed) >= 15
    for heading, values in listed.items():
        assert len(set(values)) == len(values), f"{heading} lists a value twice"
        assert set(values) == found[heading], (
            heading, sorted(set(values) ^ found[heading]))


def test_every_short_text_property_has_a_vocabulary(built):
    """A property with a handful of text values is a code list, and a code list
    nobody wrote down is one nobody can query with confidence."""
    nodes, _ = built
    values: dict[str, set] = defaultdict(set)
    for n in nodes:
        for prop, value in n.items():
            if isinstance(value, str) and not prop.startswith("_"):
                values[f"{n['_label']}.{prop}"].add(value)
    exempt = {"source", "provenance", "country_source", "hs_section_roman",
              "chokepoint", "family"}
    coded = {key for key, found in values.items()
             if len(found) <= 8 and key.split(".")[1] not in exempt}
    assert coded <= set(vocabularies()), sorted(coded - set(vocabularies()))


def test_a_tier_two_supplier_sells_no_component(built):
    nodes, edges = built
    node = {n["id"]: n for n in nodes}
    for e in edges:
        if e["_type"] != "SUPPLIES":
            continue
        tier = node[e["src"]].get("tier")
        sells_component = node[e["dst"]]["kind"] == "component"
        assert not (tier == 2 and sells_component), e["src"]
    lines = defaultdict(set)
    for e in edges:
        if e["_type"] == "SUPPLIES":
            lines[e["src"]].add(node[e["dst"]]["kind"])
    for company, kinds in lines.items():
        if node[company].get("tier") == 1:
            assert "component" in kinds, company


def test_goods_hierarchy_counts(built):
    nodes, _ = built
    chapters = Counter(n["hs_section"] for n in nodes if n["_label"] == "ProductCategory")
    section_of = {n["hs_chapter"]: n["hs_section"] for n in nodes
                  if n["_label"] == "ProductCategory"}
    products = Counter(section_of[n["hs_chapter"]] for n in nodes
                       if n["_label"] == "Product")
    rows = re.findall(r"^\| (\d+) \| [^|]+ \| (\d+) \| (\d+) \|$", text(TAXONOMY),
                      re.MULTILINE)
    assert len(rows) == 21
    for section, n_chapters, n_products in rows:
        assert int(n_chapters) == chapters[int(section)], section
        assert int(n_products) == products[int(section)], section
    empty = sum(1 for section in chapters if not products[section])
    words = ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight"]
    assert f"{words[empty]} sections have no generated product." in text(TAXONOMY)


def test_bill_of_materials_counts(built):
    nodes, edges = built
    doc = text(TAXONOMY)
    kinds = Counter(n["kind"] for n in nodes if n["_label"] == "Product")
    for kind, count in kinds.items():
        assert re.search(rf"^\s*{kind}\s+{count}\s", doc, re.MULTILINE), (kind, count)
    families = Counter(n["family"] for n in nodes if n["_label"] == "Product")
    section = doc.split("fall into 15 families")[1].split("Each family has")[0]
    quoted = {name: int(count) for name, count in
              re.findall(r"^\| ([^|]+?) \| (\d+) \|$", section, re.MULTILINE)}
    assert quoted == dict(families)

    parents = defaultdict(list)
    for e in edges:
        if e["_type"] == "COMPONENT_OF":
            parents[e["src"]].append(e["dst"])

    def levels(node_id: str) -> int:
        return 1 + max((levels(up) for up in parents[node_id]), default=0)

    deepest = max(levels(n["id"]) for n in nodes if n["_label"] == "Product")
    assert deepest == 3 and "at most three levels deep" in doc


def test_place_hierarchy_counts(built):
    nodes, _ = built
    countries = [n for n in nodes if n["_label"] == "Country"]
    count = Counter(n["_label"] for n in nodes)
    doc = text(TAXONOMY)
    regions = {n["region"] for n in countries if n.get("region")}
    subs = {n["sub_region"] for n in countries if n.get("sub_region")}
    assert re.search(rf"Country\.region\s+{len(regions)}\s", doc)
    assert re.search(rf"Country\.sub_region\s+{len(subs)}\s", doc)
    for label in ("Country", "Port", "Airport"):
        assert re.search(rf"^\s+{label}\s+{count[label]:,}$", doc, re.MULTILINE), label
    without = [n["name"] for n in countries if not n.get("region")]
    assert without == ["Antarctica"]


def test_sea_basin_counts(built):
    nodes, _ = built
    world = World([n for n in nodes if n["provenance"] == "real"])
    ports = Counter(world.basin_of.values())
    quoted = {name: int(count) for name, count in
              re.findall(r"\| `([A-Z_]+)` \| (\d+) ", text(TAXONOMY))}
    assert quoted == dict(ports)
    named = {b for a, b, *_ in SEA_LEGS} | {a for a, *_ in SEA_LEGS}
    assert named == set(ports), "a basin has no port, or a port is in no basin"
    assert f"one of {len(ports)} basins" in text(TAXONOMY)


def test_identifier_patterns(built):
    nodes, _ = built
    rows = re.findall(r"^\| (\w+) \| `(\w+):[^`]*` \| `([^`]+)` \|", text(TAXONOMY),
                      re.MULTILINE)
    prefix = {label: pre for label, pre, _ in rows}
    assert sorted(prefix) == sorted(loader.NODE_LABELS)
    ids = {n["id"] for n in nodes}
    for label, _pre, example in rows:
        assert example.split(":")[0] == prefix[label]
    for n in nodes:
        assert n["id"].split(":")[0] == prefix[n["_label"]], n["id"]
    for label, _pre, example in rows:
        if label in loader.REAL_LABELS:
            assert example in ids, f"the example {example} is not in the graph"


# --------------------------------------------------------------------------
# standards
# --------------------------------------------------------------------------

def test_the_indicator_table_matches_the_code():
    rows = dict(re.findall(r"^\| `([A-Z.]+)` \| `(\w+)` \|", text(STANDARDS), re.MULTILINE))
    assert rows == download_data.WB_INDICATORS


def test_code_formats(built):
    nodes, _ = built
    for n in nodes:
        if n["_label"] == "Country":
            assert re.fullmatch(r"[A-Z]{3}", n["iso3"]), n["iso3"]
            assert n.get("iso2") is None or re.fullmatch(r"[A-Z]{2}", n["iso2"])
        elif n["_label"] == "Airport":
            assert re.fullmatch(r"[A-Z0-9]{3}", n["iata"]), n["iata"]
            assert re.fullmatch(r"[A-Z0-9]{4}", n["icao"]), n["icao"]
        elif n["_label"] == "Port" and n["locode"]:
            assert re.fullmatch(r"[A-Z]{2}[A-Z0-9]{3}", n["locode"]), n["locode"]
        elif n["_label"] == "Chokepoint":
            assert re.fullmatch(r"Q\d+", n["wikidata_id"])
        elif n["_label"] == "ProductCategory":
            assert re.fullmatch(r"\d{2}", n["hs_chapter"])


def test_locode_count_in_the_standards_document(built):
    nodes, _ = built
    ports = [n for n in nodes if n["_label"] == "Port"]
    coded = sum(1 for p in ports if p["locode"])
    assert f"Only {coded} of {len(ports)} ports have one" in text(STANDARDS)


def test_dates_and_positions(built):
    nodes, _ = built
    day = re.compile(r"\d{4}-\d{2}-\d{2}")
    for n in nodes:
        for prop, value in n.items():
            if value is None:
                continue
            if prop.endswith("_date") or prop == "planned_arrival":
                assert day.fullmatch(value), (n["id"], prop, value)
            elif prop == "period":
                assert re.fullmatch(r"\d{4}-\d{2}", value), (n["id"], value)
            elif prop == "lat":
                assert -90 <= value <= 90, (n["id"], value)
            elif prop == "lon":
                assert -180 <= value <= 180, (n["id"], value)


def test_unit_suffixes_hold_numbers(built):
    """A property that names its unit holds a number, never text."""
    nodes, edges = built
    for row in [*nodes, *edges]:
        for prop, value in row.items():
            if prop.endswith(("_km", "_kg", "_usd", "_days", "_ft")) and value is not None:
                assert isinstance(value, (int, float)) and not isinstance(value, bool), (
                    row.get("id") or row["_type"], prop, value)


def test_every_licence_in_use_is_in_the_standards_document():
    doc = text(STANDARDS)
    spdx = {download_data.CC_BY: "CC-BY-4.0", download_data.CC0: "CC0-1.0",
            download_data.PDDL: "PDDL-1.0"}
    for src in download_data.SOURCES.values():
        if src["licence"] in spdx:
            assert f"`{spdx[src['licence']]}`" in doc, src["licence"]
    assert "`Apache-2.0`" in doc


# --------------------------------------------------------------------------
# coding standards
# --------------------------------------------------------------------------

def test_the_linter_settings_are_the_ones_documented():
    # tomllib arrived in Python 3.11; this repo supports 3.10.
    tomllib = pytest.importorskip("tomllib")
    config = tomllib.loads(text(ROOT / "pyproject.toml"))
    ruff = config["tool"]["ruff"]
    doc = text(CODING)
    assert f"at most {ruff['line-length']} characters" in doc
    rules = ruff["lint"]["select"]
    quoted = re.search(r"The ruff rule sets are (.+?)\.", doc).group(1)
    assert re.findall(r"`(\w+)`", quoted) == rules
    wanted = config["project"]["requires-python"].lstrip(">=")
    assert f"Python {wanted} or later" in doc


def test_every_module_starts_with_the_future_import():
    for folder in ("etl", "benchmarks", "mcp_server", "demo", "tests"):
        for path in sorted((ROOT / folder).glob("*.py")):
            if path.name == "__init__.py":
                continue
            assert "from __future__ import annotations" in text(path), path.name


def test_every_module_has_a_docstring():
    for folder in ("etl", "benchmarks", "mcp_server", "demo"):
        for path in sorted((ROOT / folder).glob("*.py")):
            if path.name == "__init__.py":
                continue
            assert text(path).lstrip().startswith('"""'), path.name


def test_a_limited_query_breaks_its_ties():
    from benchmarks.queries import QUERIES
    for q in QUERIES:
        if "LIMIT" not in q["cypher"]:
            continue
        order = re.search(r"ORDER BY (.+?)\nLIMIT", q["cypher"], re.DOTALL).group(1)
        assert len(order.split(",")) >= 2, (q["id"], "one sort key and a LIMIT")


def test_the_generator_uses_only_the_seeded_generator():
    source = text(ROOT / "etl" / "generate.py")
    assert "import random" not in source
    assert "random.random(" not in source and "random.choice(" not in source
    assert "date.today" not in source and "datetime.now" not in source
