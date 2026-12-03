import threading

import pytest

from lane_r700.infrastructure.event_api import RelayEventApi
from lane_r700.infrastructure.relay import BarrierOpenError, RelayError


class FakeRelay:
    def __init__(self) -> None:
        self.duration_ms: int | None = None

    def open_barrier(self, duration_ms: int) -> None:
        self.duration_ms = duration_ms


def test_post_event_opens_relay_and_returns_ok():
    relay = FakeRelay()
    api = RelayEventApi("127.0.0.1", 5000, "/events", relay, 750)

    response = api.app.test_client().post("/events", json={"event": "open"})

    assert response.status_code == 200
    assert response.get_json() == {"status": "OK"}
    assert relay.duration_ms == 750


def test_relay_failure_returns_error_response():
    class FailedRelay:
        def open_barrier(self, duration_ms: int) -> None:
            from lane_r700.infrastructure.relay import BarrierOpenError, RelayError

            raise RelayError("device unavailable")

    api = RelayEventApi("127.0.0.1", 5000, "/events", FailedRelay(), 500)

    response = api.app.test_client().post("/events")

    assert response.status_code == 500
    assert response.get_json() == {"status": "ERROR"}


def test_path_must_start_with_slash():
    relay = FakeRelay()

    with pytest.raises(ValueError, match="EVENT_API_PATH harus diawali"):
        RelayEventApi("127.0.0.1", 5000, "events", relay, 500)


def test_duration_must_be_positive():
    with pytest.raises(ValueError, match="RELAY_OPEN_DURATION_MS"):
        RelayEventApi("127.0.0.1", 5000, "/events", FakeRelay(), 0)


def test_concurrent_event_returns_409_busy():
    started = threading.Event()
    release = threading.Event()

    class BlockingRelay:
        def open_barrier(self, duration_ms: int) -> None:
            started.set()
            assert release.wait(timeout=2)

    api = RelayEventApi("127.0.0.1", 5000, "/events", BlockingRelay(), 500)
    first_status: list[int] = []

    def run_first() -> None:
        resp = api.app.test_client().post("/events")
        first_status.append(resp.status_code)

    thread = threading.Thread(target=run_first)
    thread.start()
    assert started.wait(timeout=2)

    second_response = api.app.test_client().post("/events")
    assert second_response.status_code == 409
    assert second_response.get_json() == {"status": "BUSY"}

    release.set()
    thread.join(timeout=2)
    assert first_status == [200]


def test_lock_released_after_relay_error():
    class FlakyRelay:
        def __init__(self) -> None:
            self.calls = 0

        def open_barrier(self, duration_ms: int) -> None:
            self.calls += 1
            if self.calls == 1:
                raise RelayError("serial disconnected")

    api = RelayEventApi("127.0.0.1", 5000, "/events", FlakyRelay(), 500)
    client = api.app.test_client()

    first = client.post("/events")
    second = client.post("/events")

    assert first.status_code == 500
    assert second.status_code == 200
    assert second.get_json() == {"status": "OK"}


def test_barrier_already_open_returns_409_not_ok_and_releases_lock():
    class OpenBarrierRelay:
        def __init__(self) -> None:
            self.calls = 0

        def open_barrier(self, duration_ms: int) -> None:
            self.calls += 1
            if self.calls == 1:
                raise BarrierOpenError("barrier masih terbuka")

    api = RelayEventApi("127.0.0.1", 5000, "/events", OpenBarrierRelay(), 500)
    client = api.app.test_client()

    first = client.post("/events")
    second = client.post("/events")

    assert first.status_code == 409
    assert first.get_json() == {"status": "NOT OK", "reason": "BARRIER_OPEN"}
    assert second.status_code == 200
    assert second.get_json() == {"status": "OK"}


def test_health_endpoint_returns_ok_even_while_relay_is_busy():
    started = threading.Event()
    release = threading.Event()

    class BlockingRelay:
        def open_barrier(self, duration_ms: int) -> None:
            started.set()
            assert release.wait(timeout=2)

    api = RelayEventApi("127.0.0.1", 5000, "/events", BlockingRelay(), 500)
    thread = threading.Thread(target=lambda: api.app.test_client().post("/events"))
    thread.start()
    assert started.wait(timeout=2)

    health_resp = api.app.test_client().get("/health")
    assert health_resp.status_code == 200
    assert health_resp.get_json() == {"status": "OK"}

    release.set()
    thread.join(timeout=2)
