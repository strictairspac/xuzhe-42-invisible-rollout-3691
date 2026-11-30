"""Unit tests for the evidence-fingerprint and permit-predicate domain rules.

These need no database: they pin the pure rules that decide when evidence is
reusable and which stages a client must clear before it can be exposed.
"""

import copy

import pytest

from src.domain.contract import predict
from src.domain.fixtures import SAMPLE
from src.domain.inputs import COLUMN_ORDER, Consumer, Payload
from src.domain.rehearsal import STABLE_PATHS, UPGRADE_PATHS, required_paths
from src.domain.versions import registration_fingerprint, table_fingerprint, table_shape


def _payload(**overrides) -> Payload:
    data = copy.deepcopy(SAMPLE)
    data.update(overrides)
    return Payload.model_validate(data)


def _consumers(payload: Payload) -> dict[str, Consumer]:
    return {consumer.current.name: consumer for consumer in payload.consumers}


def test_registration_fingerprint_is_stable_for_unchanged_contract():
    assert registration_fingerprint(_consumers(_payload())["PRINT-PANEL"]) == \
        registration_fingerprint(_consumers(_payload())["PRINT-PANEL"])


def test_each_contract_field_changes_its_fingerprint():
    original = _consumers(_payload())["PRINT-PANEL"]
    baseline = registration_fingerprint(original)

    variants = [
        {"read_style": "named"}, {"read_columns": ["label_text", "door_id"]},
        {"write_style": "named"}, {"write_columns": ["label_text", "door_id"]},
    ]
    for change in variants:
        data = copy.deepcopy(SAMPLE)
        data["consumers"][0]["current"].update(change)
        changed = _consumers(Payload.model_validate(data))["PRINT-PANEL"]
        assert registration_fingerprint(changed) != baseline, change


def test_one_client_change_leaves_other_fingerprint_untouched():
    base = _consumers(_payload())
    changed = copy.deepcopy(SAMPLE)
    changed["consumers"][0]["proposed"]["read_columns"] = ["door_id", "label_text", "access_code"]
    changed["consumers"][0]["proposed"]["read_style"] = "star"
    after = _consumers(Payload.model_validate(changed))
    assert registration_fingerprint(base["PRINT-PANEL"]) != registration_fingerprint(after["PRINT-PANEL"])
    assert registration_fingerprint(base["WAYFINDING"]) == registration_fingerprint(after["WAYFINDING"])


def test_table_order_and_default_both_change_the_fingerprint():
    baseline = table_fingerprint(COLUMN_ORDER, "PENDING")
    assert table_fingerprint(COLUMN_ORDER, "PENDING") == baseline
    assert table_fingerprint(("door_id", "access_code", "label_text"), "PENDING") != baseline
    assert table_fingerprint(COLUMN_ORDER, "OTHER") != baseline


def test_table_shape_reports_fingerprint_of_its_own_order():
    shape = table_shape(("access_code", "door_id", "label_text"), "X")
    assert shape["columns"] == ["access_code", "door_id", "label_text"]
    assert shape["fingerprint"] == table_fingerprint(shape["columns"], "X")


def test_required_paths_follow_whether_a_client_upgrades():
    consumers = _consumers(_payload())
    assert required_paths(consumers["PRINT-PANEL"]) == UPGRADE_PATHS
    assert required_paths(consumers["WAYFINDING"]) == STABLE_PATHS


def test_predict_is_order_sensitive_for_positional_writes():
    consumers = _consumers(_payload())
    panel = consumers["PRINT-PANEL"].current
    # A positional writer of the base two columns is fine while hidden...
    assert predict(panel, False, COLUMN_ORDER)["compatible"]
    # ...but misbinds once the column order places access_code before label_text.
    reordered = ("door_id", "access_code", "label_text")
    hidden = predict(panel, False, reordered)
    assert hidden["columns"] == ["door_id", "label_text"]
    assert hidden["compatible"]
    visible = predict(panel, True, reordered)
    assert visible["columns"] == list(reordered)
    assert not visible["read_matches"]
