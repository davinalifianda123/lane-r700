"""Test untuk decide_passage() — tabel keputusan lokal."""

import pytest

from lane_r700.domain.decision import decide_passage


def _snap(tags: list[dict], version: int = 1) -> dict:
    return {"version": version, "tags": tags}


def _tag(epc: str, active: bool = True, plate: str | None = "B 1234 ABC",
          golongan: str | None = "1") -> dict:
    vehicle = None
    if plate is not None:
        vehicle = {"plate": plate, "description": None, "golongan": golongan}
    return {"tag_id": epc, "active": active, "vehicle": vehicle}


TAG = "0xe200001234567890abcd"


# --- Property 7: tabel keputusan konsisten ---

def test_no_snapshot_gives_unknown_tag():
    d = decide_passage(None, TAG, 0.0, 300.0)
    assert d.allowed is False
    assert d.reason == "unknown_tag"


def test_unknown_epc():
    snap = _snap([_tag("0xother")])
    d = decide_passage(snap, TAG, 0.0, 300.0)
    assert d.allowed is False
    assert d.reason == "unknown_tag"


def test_inactive_tag():
    snap = _snap([_tag(TAG, active=False)])
    d = decide_passage(snap, TAG, 0.0, 300.0)
    assert d.allowed is False
    assert d.reason == "tag_inactive"


def test_tag_no_vehicle():
    snap = _snap([_tag(TAG, plate=None)])
    d = decide_passage(snap, TAG, 0.0, 300.0)
    assert d.allowed is False
    assert d.reason == "no_vehicle"


def test_tag_no_golongan():
    snap = _snap([_tag(TAG, golongan=None)])
    d = decide_passage(snap, TAG, 0.0, 300.0)
    assert d.allowed is False
    assert d.reason == "no_golongan"


def test_registered_tag_allowed():
    snap = _snap([_tag(TAG)])
    d = decide_passage(snap, TAG, 0.0, 300.0)
    assert d.allowed is True
    assert d.reason == "registered"
    assert d.plate_expected == "B 1234 ABC"
    assert d.golongan == "1"


# --- EPC case-insensitive matching ---

def test_epc_case_insensitive():
    snap = _snap([_tag("0xE200001234567890ABCD")])
    # Kirim versi lowercase
    d = decide_passage(snap, "0xe200001234567890abcd", 0.0, 300.0)
    assert d.allowed is True


# --- Property 8: snapshot stale ---

def test_stale_snapshot_sets_stale_list():
    snap = _snap([_tag(TAG)])
    # age > max_age
    d = decide_passage(snap, TAG, snapshot_age_s=400.0, max_age_s=300.0)
    assert d.stale_list is True
    # Keputusan masih boleh
    assert d.allowed is True


def test_fresh_snapshot_not_stale():
    snap = _snap([_tag(TAG)])
    d = decide_passage(snap, TAG, snapshot_age_s=100.0, max_age_s=300.0)
    assert d.stale_list is False


# --- snapshot_version diteruskan ke keputusan ---

def test_snapshot_version_in_decision():
    snap = _snap([_tag(TAG)], version=42)
    d = decide_passage(snap, TAG, 0.0, 300.0)
    assert d.snapshot_version == 42
