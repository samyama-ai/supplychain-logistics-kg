from __future__ import annotations

from etl.helpers import norm_id, rid, slug


def test_norm_id():
    assert norm_id("node", "Some Value") == "node:some_value"


def test_slug():
    assert slug("Plastics, Rubber, Leather") == "plastics_rubber_leather"
    assert slug("Animal & Animal Products") == "animal_animal_products"


def test_rid_is_zero_padded():
    assert rid("shipment", 7) == "shipment:000007"
