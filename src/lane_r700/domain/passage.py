"""Mengubah aliran baca tag menjadi passage (satu kendaraan = satu passage).

R700 membaca tag ~100 kali per detik selama tag berada di area baca.
Satu kendaraan harus tetap menjadi satu baris di riwayat, bukan ratusan.

Dua jam digunakan di sini secara sengaja dan tidak bisa dipertukarkan:

* `Passage.started_at` adalah jam R700 (wall clock). Inilah yang dicatat
  sebagai "kapan kendaraan datang" — jam lokal Beelink tidak relevan di sini.
* Idle diukur dengan jam monotonic dari pemanggil (dalam detik). Jam
  monotonic tidak bisa melompat. Mengukur idle dengan wall clock berarti
  satu langkah mundur (sinkronisasi NTP, perbaikan timezone) akan
  mengakhiri semua passage yang terbuka sekaligus.

Murni (pure): tidak ada socket, tidak ada HTTP, tidak ada jam sendiri.
Setiap saat masuk sebagai argumen — itulah yang membuat perilakunya
tepat dan mudah diuji."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class TagRead:
    """Satu event tag, dengan jam R700."""

    tag_id: str       # EPC hex dengan awalan 0x, misal "0xE200..."
    read_at: datetime # Jam R700 (wall clock, timezone-aware)


@dataclass(frozen=True)
class Passage:
    """Satu kendaraan melintas, dari baca pertama hingga idle timeout."""

    passage_id: str    # UUID4, dimint saat passage dibuka
    tag_id: str        # EPC hex
    started_at: datetime  # read_at baca pertama (jam R700)


class PassageTracker:
    """Memutuskan kapan baca tag membuka passage baru dan kapan passage berakhir.

    Sebuah passage tetap terbuka selama tag terus terbaca; ia berakhir
    hanya setelah `idle_timeout` detik tanpa pembacaan. Itulah mengapa
    kendaraan berdiri di depan antena selama 30 detik adalah satu passage,
    bukan tiga ratus.

    `now` adalah detik monotonic dari pemanggil.
    """

    def __init__(self, idle_timeout: float, new_id: Callable[[], str]) -> None:
        self._idle = idle_timeout
        self._new_id = new_id
        # tag_id → (Passage, last_seen_monotonic)
        self._open: dict[str, tuple[Passage, float]] = {}

    def observe(self, read: TagRead, now: float) -> Passage | None:
        """Catat satu baca. Kembalikan Passage hanya saat passage baru dimulai."""
        existing = self._open.get(read.tag_id)
        if existing is not None:
            # Passage sudah terbuka — perbarui last_seen saja
            self._open[read.tag_id] = (existing[0], now)
            return None
        # Passage baru
        passage = Passage(self._new_id(), read.tag_id, read.read_at)
        self._open[read.tag_id] = (passage, now)
        return passage

    def expire(self, now: float) -> list[str]:
        """Tutup passage yang sudah idle, kembalikan daftar tag yang baru berakhir."""
        ended = [
            tag_id
            for tag_id, (_, last_seen) in self._open.items()
            if now - last_seen > self._idle
        ]
        for tag_id in ended:
            del self._open[tag_id]
        return ended

    def get_passage(self, tag_id: str) -> Passage | None:
        """Ambil passage terbuka untuk tag tertentu, atau None."""
        entry = self._open.get(tag_id)
        return entry[0] if entry is not None else None
