"""Keputusan lokal apakah kendaraan boleh lewat.

Murni (pure): tidak ada I/O, tidak ada jam sendiri, hanya logika.

Tabel keputusan:
  snapshot=None                       → allowed=False, reason="unknown_tag"
  EPC tidak ditemukan di snapshot     → allowed=False, reason="unknown_tag"
  tag active=False                    → allowed=False, reason="tag_inactive"
  tag active, vehicle=None            → allowed=False, reason="no_vehicle"
  tag active, vehicle, golongan=None  → allowed=False, reason="no_golongan"
  tag active, vehicle, golongan valid → allowed=True,  reason="registered"

stale_list = snapshot_age_s > max_age_s
  Snapshot stale tidak mencegah keputusan lokal — kendaraan tetap bisa
  lewat — tapi passage dicatat dengan stale_list=True untuk audit.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class PassageDecision:
    """Hasil keputusan untuk satu passage."""

    allowed: bool
    reason: str                    # dari scanReasons: "registered", "unknown_tag", dll.
    plate_expected: str | None     # plat kendaraan terdaftar, atau None
    vehicle_description: str | None
    golongan: str | None
    stale_list: bool               # True jika snapshot lebih tua dari max_age_s
    snapshot_version: int          # 0 jika tidak ada snapshot


# Catatan: LaneSnapshot dari packages/shared adalah TypeScript. Di sini kita
# bekerja dengan dict Python hasil decode JSON dari API. Struktur yang
# diharapkan:
#
#   snapshot["version"]  : int
#   snapshot["tags"]     : list[dict]
#     tag["tag_id"]      : str  (EPC canonical, sudah lowercase "0x...")
#     tag["active"]      : bool
#     tag["vehicle"]     : dict | None
#       vehicle["plate"] : str
#       vehicle["description"] : str | None
#       vehicle["golongan"]    : str | None


def decide_passage(
    snapshot: dict[str, Any] | None,
    tag_id: str,
    snapshot_age_s: float,
    max_age_s: float,
) -> PassageDecision:
    """Putuskan apakah tag boleh lewat berdasarkan snapshot lokal.

    tag_id  — EPC hex dengan awalan 0x, sudah dinormalisasi ke lowercase.
    snapshot_age_s — usia snapshot dalam detik (float).
    max_age_s      — batas usia snapshot sebelum dianggap stale.
    """
    stale = snapshot_age_s > max_age_s and not math.isinf(snapshot_age_s) is False or snapshot_age_s > max_age_s
    version = snapshot["version"] if snapshot is not None else 0

    if snapshot is None:
        return PassageDecision(
            allowed=False,
            reason="unknown_tag",
            plate_expected=None,
            vehicle_description=None,
            golongan=None,
            stale_list=False,
            snapshot_version=0,
        )

    # Normalisasi: EPC dari snapshot sudah dalam canonical form
    tag_map: dict[str, dict] = {t["tag_id"].lower(): t for t in snapshot.get("tags", [])}
    tag = tag_map.get(tag_id.lower())

    if tag is None:
        return PassageDecision(
            allowed=False, reason="unknown_tag",
            plate_expected=None, vehicle_description=None, golongan=None,
            stale_list=stale, snapshot_version=version,
        )

    if not tag.get("active", False):
        return PassageDecision(
            allowed=False, reason="tag_inactive",
            plate_expected=None, vehicle_description=None, golongan=None,
            stale_list=stale, snapshot_version=version,
        )

    vehicle = tag.get("vehicle")
    if vehicle is None:
        return PassageDecision(
            allowed=False, reason="no_vehicle",
            plate_expected=None, vehicle_description=None, golongan=None,
            stale_list=stale, snapshot_version=version,
        )

    golongan = vehicle.get("golongan")
    if golongan is None:
        return PassageDecision(
            allowed=False, reason="no_golongan",
            plate_expected=vehicle.get("plate"), vehicle_description=vehicle.get("description"),
            golongan=None, stale_list=stale, snapshot_version=version,
        )

    return PassageDecision(
        allowed=True, reason="registered",
        plate_expected=vehicle.get("plate"), vehicle_description=vehicle.get("description"),
        golongan=golongan, stale_list=stale, snapshot_version=version,
    )


@dataclass
class PassageRecord:
    """Data passage yang akan dikirim ke API (mengikuti passageRecordSchema)."""

    passage_id: str
    tag_id: str
    gate_id: str
    read_at: str          # ISO 8601 dengan offset
    decided_at: str       # ISO 8601 dengan offset
    allowed: bool
    reason: str
    enforce_reason: str | None
    mode: str             # "off" karena tidak ada plate check
    snapshot_version: int
    stale_list: bool
    plate_expected: str | None
    vehicle_description: str | None
    # Field ANPR — selalu null karena tidak ada kamera
    plate_read: None = None
    plate_check: None = None
    plate_votes: None = None
    plate_confidence: None = None
    plate_scores: None = None
    plate_candidates: None = None
    flagged: bool = False

    def to_dict(self) -> dict:
        return {
            "passage_id": self.passage_id,
            "tag_id": self.tag_id,
            "gate_id": self.gate_id,
            "read_at": self.read_at,
            "decided_at": self.decided_at,
            "allowed": self.allowed,
            "reason": self.reason,
            "enforce_reason": self.enforce_reason,
            "mode": self.mode,
            "snapshot_version": self.snapshot_version,
            "stale_list": self.stale_list,
            "plate_expected": self.plate_expected,
            "vehicle_description": self.vehicle_description,
            "plate_read": None,
            "plate_check": None,
            "plate_votes": None,
            "plate_confidence": None,
            "plate_scores": None,
            "plate_candidates": None,
            "flagged": self.flagged,
        }
