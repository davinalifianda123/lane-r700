import pytest

from lane_r700.infrastructure.event_api import RelayEventApi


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
            from lane_r700.infrastructure.relay import RelayError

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
