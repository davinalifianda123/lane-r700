"""Relay driver factory.

Pilih implementasi berdasarkan nilai env RELAY_DRIVER:
  "dummy"          — log saja, untuk dev/testing tanpa hardware
  "arduino_serial" — Arduino Nano via USB Serial (text protocol)
"""

from __future__ import annotations

from lane_r700.application.ports import RelayDriver


class RelayError(Exception):
    """Gagal menggerakkan relay."""


class BarrierOpenError(RelayError):
    pass


def relay_driver_factory(driver_name: str, config: dict) -> RelayDriver:
    if driver_name == "dummy":
        from lane_r700.infrastructure.relay.dummy import DummyRelay
        return DummyRelay()
    if driver_name == "arduino_serial":
        from lane_r700.infrastructure.relay.arduino_serial import ArduinoSerialRelay
        return ArduinoSerialRelay(
            port=str(config.get("port", "/dev/ttyUSB0")),
            baudrate=int(config.get("baudrate", "115200")),
            timeout_ms=int(config.get("timeout_ms", "2000")),
            boot_wait_ms=int(config.get("boot_wait_ms", "2500")),
        )
    raise ValueError(f"Driver relay tidak dikenal: {driver_name!r}")
