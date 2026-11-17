"""Test untuk PassageTracker."""

from datetime import datetime, timezone

import pytest

from lane_r700.domain.passage import Passage, PassageTracker, TagRead

_NOW = datetime(2026, 11, 17, 5, 0, 0, tzinfo=timezone.utc)
_TAG_A = "0xe200001234"
_TAG_B = "0xe200005678"


def _tracker(idle: float = 5.0) -> PassageTracker:
    counter = iter(range(1000))
    return PassageTracker(idle, new_id=lambda: f"p{next(counter)}")


def _read(tag_id: str = _TAG_A) -> TagRead:
    return TagRead(tag_id=tag_id, read_at=_NOW)


# --- Property 3: tag baru selalu membuka tepat satu passage ---

def test_first_read_opens_passage():
    t = _tracker()
    result = t.observe(_read(), now=0.0)
    assert result is not None
    assert isinstance(result, Passage)
    assert result.tag_id == _TAG_A


def test_first_read_returns_passage_once():
    t = _tracker()
    first = t.observe(_read(), now=0.0)
    second = t.observe(_read(), now=0.1)
    assert first is not None
    assert second is None   # Property 4: baca ulang tidak buka passage baru


# --- Property 4: baca ulang tidak buka passage baru ---

def test_repeated_reads_same_tag_no_new_passage():
    t = _tracker(idle=5.0)
    results = [t.observe(_read(), now=float(i) * 0.5) for i in range(10)]
    opened = [r for r in results if r is not None]
    assert len(opened) == 1


# --- Property 5: passage ditutup setelah idle timeout ---

def test_expire_after_idle():
    t = _tracker(idle=5.0)
    t.observe(_read(), now=0.0)
    expired = t.expire(now=5.1)
    assert _TAG_A in expired


def test_expire_before_idle_does_nothing():
    t = _tracker(idle=5.0)
    t.observe(_read(), now=0.0)
    expired = t.expire(now=4.9)
    assert _TAG_A not in expired


def test_expire_resets_state_so_tag_can_start_new_passage():
    t = _tracker(idle=5.0)
    t.observe(_read(), now=0.0)
    t.expire(now=5.1)
    # Tag bisa mulai passage baru setelah expire
    result = t.observe(_read(), now=6.0)
    assert result is not None


# --- Property 6: dua tag berbeda independen ---

def test_two_tags_independent_passages():
    t = _tracker(idle=5.0)
    pa = t.observe(_read(_TAG_A), now=0.0)
    pb = t.observe(_read(_TAG_B), now=0.0)
    assert pa is not None
    assert pb is not None
    assert pa.passage_id != pb.passage_id


def test_expire_one_tag_does_not_affect_other():
    t = _tracker(idle=5.0)
    t.observe(_read(_TAG_A), now=0.0)
    t.observe(_read(_TAG_B), now=0.0)

    # Hanya A yang di-refresh, B idle
    t.observe(_read(_TAG_A), now=4.0)

    # Pada t=5.1, B sudah idle tapi A belum
    expired = t.expire(now=5.1)
    assert _TAG_B in expired
    assert _TAG_A not in expired
