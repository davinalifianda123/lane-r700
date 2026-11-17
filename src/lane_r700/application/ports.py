"""Ports (interfaces) untuk Lane Service R700.

Semua dependensi eksternal diakses melalui protokol ini, sehingga:
- Domain dan application layer tidak bergantung pada implementasi konkret.
- Implementasi dapat diganti (mis. USB HID → Modbus) tanpa mengubah logika.
- Testing bisa pakai implementasi palsu (fake/mock).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from lane_r700.domain.passage import Passage, TagRead
    from lane_r700.domain.decision import PassageRecord


@runtime_checkable
class RelayDriver(Protocol):
    """Menggerakkan relay penghalang (barrier)."""

    def open_barrier(self, duration_ms: int) -> None:
        """Aktifkan relay selama duration_ms milidetik.

        Blokir hingga relay selesai (open + tunggu + close).
        Lempar RelayError jika perangkat tidak ditemukan atau perintah gagal.
        """
        ...


@runtime_checkable
class SnapshotStore(Protocol):
    """Menyimpan dan menyediakan snapshot tag list dari API."""

    def get(self) -> object | None:
        """Kembalikan snapshot di memori. None jika belum ada sama sekali."""
        ...

    def age_seconds(self) -> float:
        """Detik sejak snapshot terakhir diunduh. Infinity jika belum ada."""
        ...

    def refresh(self) -> bool:
        """Hubungi API, unduh jika ada versi lebih baru. True = diperbarui."""
        ...


@runtime_checkable
class PassageUploader(Protocol):
    """Mengirim hasil passage ke backend API."""

    def upload(self, record: "PassageRecord") -> None:
        """Upload passage ke API. Jika gagal, tambahkan ke spool lokal."""
        ...

    def drain(self) -> int:
        """Kirim ulang entri spool, kembalikan jumlah yang berhasil terkirim."""
        ...
