"""Ports (interfaces) untuk Lane Service R700.

Semua dependensi eksternal diakses melalui protokol ini, sehingga:
- Domain dan application layer tidak bergantung pada implementasi konkret.
- Implementasi dapat diganti (mis. USB HID → Modbus) tanpa mengubah logika.
- Testing bisa pakai implementasi palsu (fake/mock).
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class RelayDriver(Protocol):
    """Controls the barrier relay."""

    def open_barrier(self, duration_ms: int) -> None:
        """Pulse the relay and return only after it has closed again."""
        ...
