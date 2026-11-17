"""Relay driver factory.

Pilih implementasi berdasarkan nilai env RELAY_DRIVER:
  "dummy"   — log saja, untuk dev/testing tanpa hardware
  "usb_hid" — USB HID relay module (CH340-based)
"""

from __future__ import annotations

from lane_r700.application.ports import RelayDriver


class RelayError(Exception):
    """Gagal menggerakkan relay."""


def relay_driver_factory(driver_name: str, config: dict) -> RelayDriver:
    if driver_name == "dummy":
        from lane_r700.infrastructure.relay.dummy import DummyRelay
        return DummyRelay()
    if driver_name == "usb_hid":
        from lane_r700.infrastructure.relay.usb_hid import UsbHidRelay
        return UsbHidRelay(
            vendor_id=int(config.get("vendor_id", "0x16c0"), 16),
            product_id=int(config.get("product_id", "0x05df"), 16),
            channel=int(config.get("channel", "1")),
        )
    raise ValueError(f"Driver relay tidak dikenal: {driver_name!r}")
