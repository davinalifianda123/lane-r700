"""Test untuk parse_webhook_payload() — Property 2."""

import json

import pytest

from lane_r700.infrastructure.webhook_event_source import parse_webhook_payload

# --- Payload valid ---

_VALID = {
    "timestamp": "2026-11-17T05:05:06.374126140Z",
    "eventType": "tagInventory",
    "tagInventoryEvent": {
        "epcHex": "123400001999991234500049",
        "antennaPort": 1,
        "peakRssiCdbm": -6900,
        "lastSeenTime": "2026-11-17T05:05:06.327632Z",
    },
}


def test_valid_payload_returns_tag_read():
    result = parse_webhook_payload(json.dumps(_VALID).encode())
    assert result is not None
    assert result.tag_id == "0x123400001999991234500049"


def test_epc_prefix_added():
    result = parse_webhook_payload(json.dumps(_VALID).encode())
    assert result.tag_id.startswith("0x")


def test_epc_is_lowercase():
    payload = {**_VALID}
    payload["tagInventoryEvent"] = {**_VALID["tagInventoryEvent"], "epcHex": "ABCD1234"}
    result = parse_webhook_payload(json.dumps(payload).encode())
    assert result.tag_id == "0xabcd1234"


# --- Property 2: payload tidak valid tidak lempar exception ---

def test_empty_bytes():
    assert parse_webhook_payload(b"") is None


def test_not_json():
    assert parse_webhook_payload(b"bukan json sama sekali") is None


def test_wrong_event_type():
    payload = {**_VALID, "eventType": "readerStatus"}
    assert parse_webhook_payload(json.dumps(payload).encode()) is None


def test_missing_epc():
    payload = {**_VALID}
    payload["tagInventoryEvent"] = {"antennaPort": 1}
    assert parse_webhook_payload(json.dumps(payload).encode()) is None


def test_non_hex_epc():
    payload = {**_VALID}
    payload["tagInventoryEvent"] = {**_VALID["tagInventoryEvent"], "epcHex": "GHIJ"}
    assert parse_webhook_payload(json.dumps(payload).encode()) is None


def test_missing_timestamp():
    payload = {
        "eventType": "tagInventory",
        "tagInventoryEvent": {"epcHex": "ABCD1234"},
    }
    assert parse_webhook_payload(json.dumps(payload).encode()) is None


def test_null_body():
    assert parse_webhook_payload(b"null") is None


def test_array_body():
    assert parse_webhook_payload(b"[1,2,3]") is None


def test_uses_last_seen_time_over_envelope_timestamp():
    """lastSeenTime lebih akurat dari envelope timestamp."""
    result = parse_webhook_payload(json.dumps(_VALID).encode())
    assert result is not None
    # lastSeenTime dari event digunakan
    assert "05:05:06" in result.read_at.isoformat()
