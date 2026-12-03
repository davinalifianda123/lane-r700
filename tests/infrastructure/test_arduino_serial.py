import pytest

from lane_r700.infrastructure.relay import BarrierOpenError, RelayError, relay_driver_factory
from lane_r700.infrastructure.relay.arduino_serial import ArduinoSerialRelay


class FakeSerialConnection:
    def __init__(self, responses: list[bytes], fail_write_on: set[str] | None = None) -> None:
        self._responses = list(responses)
        self._fail_write_on = fail_write_on or set()
        self.writes: list[str] = []
        self.timeout: float | None = None
        self.closed = False
        self.reset_input_calls = 0

    def write(self, data: bytes) -> int:
        text = data.decode("ascii").strip()
        if text in self._fail_write_on:
            raise OSError("serial write failed")
        self.writes.append(text)
        return len(data)

    def flush(self) -> None:
        return None

    def reset_input_buffer(self) -> None:
        self.reset_input_calls += 1

    def readline(self) -> bytes:
        if not self._responses:
            return b""
        return self._responses.pop(0)

    def close(self) -> None:
        self.closed = True


def test_persistent_connection_and_open_barrier():
    conn = FakeSerialConnection([b"PONG\n", b"OK\n", b"OK\n"])
    opened_ports: list[str] = []

    def factory(**kwargs):
        opened_ports.append(kwargs["port"])
        return conn

    relay = ArduinoSerialRelay(
        port="/dev/ttyUSB0",
        baudrate=115200,
        timeout_ms=2000,
        boot_wait_ms=1000,
        serial_factory=factory,
    )

    relay.open_barrier(500)
    relay.open_barrier(750)

    assert opened_ports == ["/dev/ttyUSB0"]
    assert conn.writes == ["PING", "OPEN:500", "OPEN:750"]
    assert conn.timeout == pytest.approx(2.75)
    assert conn.reset_input_calls == 2


def test_handshake_handles_dtr_boot_ready_banner():
    conn = FakeSerialConnection([b"", b"READY\n", b"PONG\n", b"OK\n"])
    relay = ArduinoSerialRelay(
        port="/dev/ttyUSB0",
        timeout_ms=1500,
        boot_wait_ms=1000,
        serial_factory=lambda **_: conn,
    )

    relay.open_barrier(300)

    assert conn.writes == ["PING", "PING", "PING", "OPEN:300"]


def test_reconnects_once_when_stale_connection_fails_before_write():
    stale_conn = FakeSerialConnection([b"PONG\n"], fail_write_on={"OPEN:500"})
    fresh_conn = FakeSerialConnection([b"PONG\n", b"OK\n"])
    connections = [stale_conn, fresh_conn]

    relay = ArduinoSerialRelay(
        port="/dev/ttyUSB0",
        serial_factory=lambda **_: connections.pop(0),
    )

    # First call uses stale_conn for handshake, fails on OPEN write, reconnects to fresh_conn.
    relay.open_barrier(500)

    assert stale_conn.closed is True
    assert fresh_conn.writes == ["PING", "OPEN:500"]


def test_arduino_error_reply_raises_relay_error():
    conn = FakeSerialConnection([b"PONG\n", b"ERR:INVALID_DURATION\n"])
    relay = ArduinoSerialRelay(
        port="/dev/ttyUSB0",
        serial_factory=lambda **_: conn,
    )

    with pytest.raises(RelayError, match="ERR:INVALID_DURATION"):
        relay.open_barrier(500)


def test_barrier_open_reply_raises_barrier_open_error_and_keeps_connection():
    conn = FakeSerialConnection([b"PONG\n", b"ERR:BARRIER_OPEN\n", b"OK\n"])
    relay = ArduinoSerialRelay(
        port="/dev/ttyUSB0",
        serial_factory=lambda **_: conn,
    )

    with pytest.raises(BarrierOpenError):
        relay.open_barrier(500)

    assert conn.closed is False
    relay.open_barrier(500)
    assert conn.writes == ["PING", "OPEN:500", "OPEN:500"]


def test_timeout_waiting_for_ok_resets_connection():
    conn = FakeSerialConnection([b"PONG\n"])
    relay = ArduinoSerialRelay(
        port="/dev/ttyUSB0",
        serial_factory=lambda **_: conn,
    )

    with pytest.raises(RelayError, match="Timeout menunggu konfirmasi OK"):
        relay.open_barrier(500)

    assert conn.closed is True


def test_handshake_timeout_closes_connection():
    conn = FakeSerialConnection([])
    relay = ArduinoSerialRelay(
        port="/dev/ttyUSB0",
        boot_wait_ms=50,
        serial_factory=lambda **_: conn,
    )

    with pytest.raises(RelayError, match="Timeout handshake"):
        relay.open_barrier(500)

    assert conn.closed is True


def test_factory_builds_arduino_serial_and_rejects_unknown():
    relay = relay_driver_factory(
        "arduino_serial",
        {
            "port": "/dev/ttyACM0",
            "baudrate": "9600",
            "timeout_ms": "3000",
            "boot_wait_ms": "1500",
        },
    )
    assert isinstance(relay, ArduinoSerialRelay)

    with pytest.raises(ValueError, match="Driver relay tidak dikenal"):
        relay_driver_factory("usb_hid", {})
