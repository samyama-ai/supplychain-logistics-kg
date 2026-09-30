"""The build and the pre-load checks -- the half that needs no engine.

A dangling edge endpoint is the failure worth guarding: `create_edges` resolves
endpoints with `MATCH ... WHERE v.id = ...`, so a missing endpoint makes the
MATCH find nothing, the CREATE act on no rows, and the statement succeed having
created nothing.
"""
from __future__ import annotations

import copy
import json
from collections import Counter

import pytest

from etl import loader
from etl.generate import DIVERTIBLE, basin, sea_route
from etl.helpers import REAL, SYNTHETIC, cypher_literal, edge, node, props_map


def by_label(nodes, label):
    return [n for n in nodes if n["_label"] == label]


# --------------------------------------------------------------------------
# the real layer
# --------------------------------------------------------------------------

def test_real_layer_is_internally_consistent(real_graph):
    nodes, edges, _ = real_graph
    assert loader.check_integrity(nodes, edges) == []
    assert {n["provenance"] for n in nodes} == {REAL}
    assert {e["provenance"] for e in edges} == {REAL}
    assert {n["_label"] for n in nodes} == set(loader.REAL_LABELS)


def test_the_real_layer_holds_places_and_codes_only(real_graph):
    """No traffic, no trade, no events: no unrestricted source supplies them,
    so none may appear stamped real."""
    _, edges, _ = real_graph
    assert {e["_type"] for e in edges} == {"LOCATED_IN", "PART_OF"}


def test_unjoinable_rows_are_dropped_and_counted(real_graph):
    """The fixture plants one bad row of each kind. Each must be left out AND
    reported, so a join that starts shrinking is seen."""
    _, _, dropped = real_graph
    assert dropped == {
        "hs_chapters_dropped_no_section": 1,
        "ports_dropped_listed_twice": 1,
        "ports_dropped_no_country_within_50km": 1,
        "ports_dropped_unknown_country": 1,
        "airports_dropped_unknown_country": 1,
    }


def test_the_newest_indicator_value_wins_and_keeps_its_year(real_graph):
    nodes, _, _ = real_graph
    china = next(n for n in nodes if n["id"] == "country:CHN")
    assert china["lpi_overall"] == 2.0 and china["lpi_overall_year"] == 2022


def test_a_country_with_no_score_has_no_score_property(real_graph):
    """Absent, not zero: a zero would rank Bolivia as the worst performer."""
    nodes, _, _ = real_graph
    bolivia = next(n for n in nodes if n["id"] == "country:BOL")
    assert "lpi_overall" not in bolivia
    assert bolivia["landlocked_developing"] is True


def test_only_large_airports_with_a_code_are_kept(real_graph):
    nodes, _, _ = real_graph
    names = {n["name"] for n in by_label(nodes, "Airport")}
    assert "Too small" not in names and "No code" not in names
    assert len(names) == 18


def test_a_port_takes_its_country_from_the_nearest_location(real_graph):
    nodes, _, _ = real_graph
    for port in by_label(nodes, "Port"):
        if port["name"].startswith("Testport "):
            assert port["iso3"] == port["name"].split()[1].split("-")[0], port["name"]
        assert port["country_match_km"] <= 50.0


def test_a_port_takes_a_code_only_from_a_port_of_the_same_name(real_graph):
    """The nearest location is a neighbouring town. Its code must not be
    handed to the port."""
    nodes, _, _ = real_graph
    ports = {p["name"]: p for p in by_label(nodes, "Port")}
    assert ports["Testport CHN-1"]["locode"] == "CNT00"
    assert ports["Testport CHN-2"]["locode"] is None
    assert not any((p["locode"] or "")[2:].startswith("N") for p in ports.values())


def test_a_port_listed_twice_is_kept_once_at_its_best_rank(real_graph):
    nodes, _, _ = real_graph
    twice = [p for p in by_label(nodes, "Port") if p["name"] == "Testport CHN-1"]
    assert len(twice) == 1 and twice[0]["scale_rank"] == 3


def test_locode_coordinates_are_parsed():
    from etl.real_layer import parse_locode_coords
    assert parse_locode_coords("5155N 00430E") == (51 + 55 / 60, 4.5)
    assert parse_locode_coords("2356S 04619W") == (-(23 + 56 / 60), -(46 + 19 / 60))
    assert parse_locode_coords("") is None
    assert parse_locode_coords("somewhere") is None


def test_every_chokepoint_the_router_names_is_in_the_data(real_graph):
    from etl.download_data import CHOKEPOINTS
    from etl.generate import CHOKEPOINT_SCENARIOS, SEA_LEGS
    nodes, _, _ = real_graph
    known = {n["name"] for n in by_label(nodes, "Chokepoint")}
    assert known == set(CHOKEPOINTS.values())
    assert {s for *_, straits in SEA_LEGS for s in straits} <= known
    assert {t for s in CHOKEPOINT_SCENARIOS for t in s["targets"]} <= known


# --------------------------------------------------------------------------
# the generated layer
# --------------------------------------------------------------------------

def test_full_graph_is_internally_consistent(full_graph):
    nodes, edges, _ = full_graph
    assert loader.check_integrity(nodes, edges) == []
    assert {n["_label"] for n in nodes} == set(loader.NODE_LABELS)


def test_generation_is_deterministic(raw_dir, full_graph):
    nodes, edges, _ = full_graph
    again_nodes, again_edges, _ = loader.build("all", seed=20260929, scale=0.05,
                                               raw_dir=raw_dir)
    assert json.dumps([nodes, edges], sort_keys=True) == json.dumps(
        [again_nodes, again_edges], sort_keys=True)


def test_a_different_seed_gives_a_different_graph(raw_dir, full_graph):
    nodes, _, _ = full_graph
    other, _, _ = loader.build("all", seed=1, scale=0.05, raw_dir=raw_dir)
    names = {n["name"] for n in by_label(nodes, "Company")}
    assert names != {n["name"] for n in by_label(other, "Company")}


def test_the_generator_leaves_the_real_layer_untouched(real_graph, full_graph):
    """Generating must not add to, remove from or edit what the sources said."""
    real_nodes, real_edges, _ = real_graph
    nodes, edges, _ = full_graph
    assert nodes[:len(real_nodes)] == real_nodes
    assert edges[:len(real_edges)] == real_edges


def test_every_generated_node_is_stamped_synthetic(full_graph):
    nodes, _, _ = full_graph
    for n in nodes:
        if n["_label"] in loader.SYNTHETIC_LABELS:
            assert n["provenance"] == SYNTHETIC and n["source"] == "generated", n["id"]


def test_every_product_has_at_least_two_sources(full_graph):
    nodes, edges, _ = full_graph
    sources = Counter(e["dst"] for e in edges if e["_type"] == "SUPPLIES")
    for product in by_label(nodes, "Product"):
        assert sources[product["id"]] >= 2, product["name"]


def test_only_delivered_shipments_claim_to_be_on_time(full_graph):
    nodes, _, _ = full_graph
    for s in by_label(nodes, "Shipment"):
        if s["status"] == "delivered":
            assert "on_time" in s and "arrival_date" in s
        else:
            assert "on_time" not in s and "arrival_date" not in s
        if s["status"] == "booked":
            assert s["delay_days"] == 0 and s["rerouted"] is False


def test_a_rerouted_shipment_avoids_what_it_was_rerouted_around(full_graph):
    nodes, edges, _ = full_graph
    name = {n["id"]: n["name"] for n in by_label(nodes, "Chokepoint")}
    rerouted = {s["id"] for s in by_label(nodes, "Shipment") if s["rerouted"]}
    assert rerouted, "the fixture should produce at least one rerouted shipment"
    for e in edges:
        if e["_type"] == "TRANSITS" and e["src"] in rerouted:
            assert name[e["dst"]] not in DIVERTIBLE


def test_a_landlocked_economy_ships_through_the_nearest_foreign_ports(real_graph):
    """Switzerland has no port. Its gateways must be the ports nearest its
    airport, and none of them its own."""
    from etl.generate import World
    nodes, _, _ = real_graph
    gateways = [p for p, _ in World(nodes).gateways["CHE"]]
    assert [p["iso3"] for p in gateways][:2] == ["NLD", "DEU"]
    assert "CHE" not in {p["iso3"] for p in gateways}


def test_anchor_economies_are_skipped_where_the_data_lacks_them(full_graph):
    """The fixture has no Austria. The generator must carry on without it
    rather than place companies in a country that is not there."""
    from etl.generate import ANCHOR_ECONOMIES
    nodes, _, _ = full_graph
    known = {n["iso3"] for n in by_label(nodes, "Country")}
    assert not set(ANCHOR_ECONOMIES) & known
    assert {n["iso3"] for n in by_label(nodes, "Company")} <= known


def test_hand_picked_gateways_replace_the_ranked_ones(real_graph, monkeypatch):
    """Where gateways are named by hand, only those are used, at equal weight,
    and a name the data lacks is ignored rather than invented."""
    from etl import generate
    nodes, _, _ = real_graph
    monkeypatch.setattr(generate, "GATEWAY_PORTS",
                        {"CHN": ("Testport CHN-2", "No Such Port")})
    gateways = generate.World(nodes).gateways
    assert [(p["name"], w) for p, w in gateways["CHN"]] == [("Testport CHN-2", 1.0)]
    assert len(gateways["IND"]) == 2       # untouched: still chosen by rank


def test_every_generated_edge_is_stamped_synthetic(real_graph, full_graph):
    real_edges = len(real_graph[1])
    _, edges, _ = full_graph
    assert {e["provenance"] for e in edges[real_edges:]} == {SYNTHETIC}


def test_monthly_traffic_is_counted_from_the_shipments(full_graph):
    """Not generated separately: a second set of invented figures would
    disagree with the shipments, and a query joining the two would show it."""
    nodes, edges, _ = full_graph
    node_of = {n["id"]: n for n in nodes}
    counted: Counter = Counter()
    for e in edges:
        if e["_type"] == "TRANSITS" and node_of[e["src"]]["status"] != "booked":
            counted[(e["dst"], node_of[e["src"]]["depart_date"][:7])] += 1
    months = {}
    for e in edges:
        if e["_type"] == "OBSERVED_AT":
            month = node_of[e["src"]]
            months[(e["dst"], month["period"])] = month["shipments"]
    assert months == dict(counted)


def test_scenario_disruptions_are_named_as_scenarios(full_graph):
    """A generated event must not be mistakable for a record of a real one."""
    nodes, _, _ = full_graph
    for event in by_label(nodes, "Disruption"):
        assert event["name"].startswith("Scenario: "), event["name"]
        assert event["provenance"] == SYNTHETIC


# --------------------------------------------------------------------------
# routing
# --------------------------------------------------------------------------

def test_basins():
    assert basin(51.9, 4.1, "Europe") == "N_EUROPE"
    assert basin(54.4, 18.7, "Europe") == "BALTIC"
    assert basin(46.5, 30.7, "Europe") == "BLACK_SEA"
    assert basin(31.2, 32.3, "Africa") == "MED"
    assert basin(21.5, 39.2, "Asia") == "RED_SEA"
    assert basin(25.0, 55.0, "Asia") == "PERSIAN_GULF"
    assert basin(19.0, 73.0, "Asia") == "INDIAN_N"
    assert basin(1.3, 103.8, "Asia") == "SE_ASIA"
    assert basin(31.0, 122.0, "Asia") == "E_ASIA"
    assert basin(33.7, -118.2, "Americas") == "NA_WEST"
    assert basin(40.7, -74.0, "Americas") == "NA_EAST"
    assert basin(-33.0, -71.6, "Americas") == "SA_WEST"
    assert basin(-23.9, -46.3, "Americas") == "SA_EAST"
    assert basin(-33.9, 151.2, "Oceania") == "OCEANIA"


def test_russias_pacific_coast_is_not_in_europe():
    """Russia's UN region is Europe; Vladivostok faces the Sea of Japan."""
    assert basin(43.1, 131.9, "Europe") == "E_ASIA"


def test_asia_to_europe_goes_through_suez():
    _, straits = sea_route("E_ASIA", "N_EUROPE")
    assert straits == ["Strait of Malacca", "Bab-el-Mandeb", "Suez Canal",
                       "Strait of Gibraltar"]


def test_a_route_reads_the_same_backwards():
    _, out = sea_route("E_ASIA", "N_EUROPE")
    _, back = sea_route("N_EUROPE", "E_ASIA")
    assert back == list(reversed(out))


def test_closing_the_red_sea_sends_traffic_round_the_cape():
    normal_km, _ = sea_route("E_ASIA", "N_EUROPE")
    detour_km, straits = sea_route("E_ASIA", "N_EUROPE", frozenset(DIVERTIBLE))
    assert "Cape of Good Hope" in straits
    assert not DIVERTIBLE.intersection(straits)
    assert detour_km > normal_km


def test_the_gulf_is_only_reached_through_hormuz():
    for other in ("E_ASIA", "N_EUROPE", "NA_EAST", "INDIAN_N"):
        assert "Strait of Hormuz" in sea_route("PERSIAN_GULF", other)[1]


def test_a_voyage_within_one_sea_crosses_nothing():
    assert sea_route("E_ASIA", "E_ASIA") == (0.0, [])


def test_a_voyage_is_measured_through_the_chokepoints_it_crosses(real_graph):
    """The distance must be at least the great circle, and going round the
    Cape must be longer than going through Suez."""
    from etl.generate import World
    from etl.real_layer import haversine_km
    nodes, _, _ = real_graph
    world = World(nodes)
    port = {p["name"]: p for p in world.ports}
    china, holland = port["Testport CHN-1"], port["Testport NLD-1"]
    km, straits = world.voyage(china, holland)
    assert "Suez Canal" in straits
    assert km > haversine_km(china["lat"], china["lon"], holland["lat"], holland["lon"])
    round_cape, detour = world.voyage(china, holland, frozenset(DIVERTIBLE))
    assert detour == ["Cape of Good Hope"] and round_cape > km


# --------------------------------------------------------------------------
# the integrity checks themselves
# --------------------------------------------------------------------------

def test_a_dangling_endpoint_is_caught(real_graph):
    nodes, edges, _ = real_graph
    broken = edges + [edge("LOCATED_IN", nodes[0]["id"], "country:NOPE", REAL)]
    assert any("country:NOPE" in p for p in loader.check_integrity(nodes, broken))


def test_a_duplicate_id_is_caught(real_graph):
    nodes, edges, _ = real_graph
    assert any("duplicate id" in p
               for p in loader.check_integrity(nodes + [nodes[0]], edges))


def test_a_generated_node_passing_as_real_is_caught(full_graph):
    nodes, edges, _ = full_graph
    forged = copy.deepcopy(nodes)
    company = next(n for n in forged if n["_label"] == "Company")
    company["provenance"] = REAL
    assert any("invariant 1" in p for p in loader.check_integrity(forged, edges))


def port_ids(nodes, count):
    return [n["id"] for n in nodes if n["_label"] == "Port"][:count]


def test_an_invented_lane_passing_as_real_is_caught(real_graph):
    """Both ports are real. The lane between them is not, and must say so."""
    nodes, edges, _ = real_graph
    a, b = port_ids(nodes, 2)
    forged = edges + [edge("CONNECTS_TO", a, b, REAL, distance_km=1.0)]
    assert any("invariant 2" in p for p in loader.check_integrity(nodes, forged))
    honest = edges + [edge("CONNECTS_TO", a, b, SYNTHETIC, distance_km=1.0)]
    assert loader.check_integrity(nodes, honest) == []


def test_a_real_stamp_on_an_edge_from_a_generated_node_is_caught(full_graph):
    nodes, edges, _ = full_graph
    facility = next(n for n in nodes if n["_label"] == "Facility")
    forged = edges + [edge("LOCATED_IN", facility["id"], "country:CHN", REAL)]
    assert any("invariant 2" in p for p in loader.check_integrity(nodes, forged))


def test_a_real_edge_stamped_synthetic_is_caught(real_graph):
    """The stamp must be right in both directions, or the real share of the
    graph is understated."""
    nodes, edges, _ = real_graph
    wrong = [dict(edges[0], provenance=SYNTHETIC)] + edges[1:]
    assert any("invariant 2" in p for p in loader.check_integrity(nodes, wrong))


def test_an_edge_cannot_be_made_without_provenance():
    with pytest.raises(TypeError):
        edge("LOCATED_IN", "port:1", "country:CHN")
    with pytest.raises(ValueError):
        edge("LOCATED_IN", "port:1", "country:CHN", "guessed")


def test_an_impact_from_a_disruption_the_shipment_missed_is_caught(full_graph):
    nodes, edges, _ = full_graph
    red_sea = next(n for n in nodes if n["_label"] == "Disruption"
                   and n["name"] == "Scenario: Red Sea route disrupted")
    early = next(n for n in nodes if n["_label"] == "Shipment"
                 and n.get("arrival_date", "9999") < red_sea["from_date"])
    invented = edges + [edge("IMPACTED_BY", early["id"], red_sea["id"], SYNTHETIC,
                             effect="rerouted")]
    assert any("invariant 3" in p for p in loader.check_integrity(nodes, invented))


def test_a_sea_shipment_with_no_destination_is_caught(full_graph):
    nodes, edges, _ = full_graph
    sea = next(n for n in nodes if n["_label"] == "Shipment" and n["mode"] == "sea")
    cut = [e for e in edges
           if not (e["_type"] == "DESTINATION" and e["src"] == sea["id"])]
    assert any("invariant 4" in p and sea["id"] in p
               for p in loader.check_integrity(nodes, cut))


def test_missing_data_is_refused_not_loaded_partially(tmp_path):
    with pytest.raises(loader.MissingData, match="download_data"):
        loader.build("real", raw_dir=tmp_path)


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------

def test_string_literals_are_double_quoted_and_escaped():
    assert cypher_literal("plain") == '"plain"'
    assert cypher_literal('has "quotes"') == '"has \\"quotes\\""'
    assert cypher_literal("Saint John's") == '"Saint John\'s"'
    assert cypher_literal("two\nlines") == '"two lines"'
    assert cypher_literal(None) == "null"
    assert cypher_literal(True) == "true"
    assert cypher_literal(2.5) == "2.5"


def test_null_properties_are_dropped_not_written():
    out = props_map({"_label": "X", "id": "a:1", "year": None, "rate": 3.5})
    assert "year" not in out and "_label" not in out
    assert 'id: "a:1"' in out and "rate: 3.5" in out


def test_a_node_cannot_be_made_without_provenance():
    with pytest.raises(ValueError):
        node("Port", "port:1", "guessed", "https://example.org")
    with pytest.raises(ValueError):
        node("Port", "port:1", REAL, "generated")
    with pytest.raises(ValueError):
        node("Company", "company:1", SYNTHETIC, "https://example.org")
    with pytest.raises(ValueError):
        node("Port", "port:1", REAL, "")


def test_dry_run_writes_every_node_and_edge(full_graph, tmp_path):
    nodes, edges, _ = full_graph
    out = loader.write_cypher(nodes, edges, tmp_path / "load.cypher")
    text = out.read_text(encoding="utf-8")
    assert text.count("\nCREATE (:") == len(nodes)
    assert text.count("\nMATCH (a:") == len(edges)
    assert "'" not in text  # no single-quoted literals
