"""The readiness snapshot exists to keep /health/ready from amplifying load.

The endpoint re-probes PostgreSQL, NATS, the mail intake path and every loaded
module on each call, and the 1 vCPU host cannot absorb N of those rounds at
once. These tests pin the two properties that make the fix real rather than
cosmetic: at most one probe round per TTL window, and concurrent callers share
the refresh that is already running.
"""

import threading
import time

import pytest
from fastapi.testclient import TestClient

from autograder_host.readiness import (
    DEFAULT_TTL_SECONDS,
    ReadinessSnapshot,
    ttl_from_environment,
)


class FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def test_reads_within_the_ttl_share_one_probe_round() -> None:
    clock = FakeClock()
    snapshot = ReadinessSnapshot[int](2.5, clock=clock)
    calls: list[int] = []

    def loader() -> list[int]:
        calls.append(1)
        return [len(calls)]

    for _ in range(5):
        snapshot.read(loader)
        clock.advance(0.1)

    assert len(calls) == 1
    assert snapshot.refreshes == 1


def test_a_read_after_the_ttl_refreshes() -> None:
    clock = FakeClock()
    snapshot = ReadinessSnapshot[int](2.5, clock=clock)
    calls: list[int] = []

    def loader() -> list[int]:
        calls.append(1)
        return [len(calls)]

    snapshot.read(loader)
    clock.advance(2.6)
    assert snapshot.read(loader) == [2]
    assert len(calls) == 2


def test_a_zero_ttl_always_refreshes() -> None:
    snapshot = ReadinessSnapshot[int](0.0)
    calls: list[int] = []

    def loader() -> list[int]:
        calls.append(1)
        return [len(calls)]

    snapshot.read(loader)
    snapshot.read(loader)

    assert len(calls) == 2


def test_negative_ttl_is_rejected() -> None:
    with pytest.raises(ValueError):
        ReadinessSnapshot[int](-1.0)


@pytest.mark.parametrize(
    "environ,expected",
    [
        ({}, DEFAULT_TTL_SECONDS),
        ({"HOST_READINESS_TTL_SECONDS": "0"}, 0.0),
        ({"HOST_READINESS_TTL_SECONDS": "5"}, 5.0),
        ({"HOST_READINESS_TTL_SECONDS": "not-a-number"}, DEFAULT_TTL_SECONDS),
        ({"HOST_READINESS_TTL_SECONDS": "-3"}, 0.0),
        ({"HOST_READINESS_TTL_SECONDS": "  "}, DEFAULT_TTL_SECONDS),
    ],
)
def test_ttl_from_environment(environ, expected) -> None:
    assert ttl_from_environment(environ) == expected


def test_concurrent_reads_share_one_refresh() -> None:
    """N simultaneous probes must cost one probe round, not N."""
    clock = FakeClock()
    snapshot = ReadinessSnapshot[int](2.5, clock=clock)
    calls: list[int] = []
    in_loader = threading.Event()
    release = threading.Event()

    def slow_loader() -> list[int]:
        calls.append(1)
        in_loader.set()
        release.wait(2.0)
        return [len(calls)]

    results: list[list[int]] = []
    errors: list[BaseException] = []

    def worker() -> None:
        try:
            results.append(list(snapshot.read(slow_loader)))
        except BaseException as exc:  # pragma: no cover - surfaced below
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for thread in threads:
        thread.start()
    # Let the first caller enter the loader, then pile the rest up behind it.
    assert in_loader.wait(2.0)
    time.sleep(0.05)
    release.set()
    for thread in threads:
        thread.join(5.0)

    assert not errors
    assert len(calls) == 1
    assert results == [[1]] * 8


def test_ready_endpoint_probes_once_per_ttl(monkeypatch) -> None:
    import importlib.metadata

    from autograder_platform import HealthReport, ModuleDescriptor

    monkeypatch.setattr(importlib.metadata, "entry_points", lambda **kwargs: [])
    monkeypatch.delenv("AUTOGRADER_MODULES", raising=False)
    monkeypatch.setenv("HOST_READINESS_TTL_SECONDS", "60")

    from autograder_host import main

    probe_calls: list[str] = []

    class Module:
        def __init__(self, name: str) -> None:
            self.descriptor = ModuleDescriptor(name, "test")

        def router(self, context):
            from fastapi import APIRouter

            return APIRouter()

        def health(self, context):
            probe_calls.append(self.descriptor.module)
            return HealthReport(self.descriptor.module, True)

    monkeypatch.setattr(main, "_load_modules", lambda: [Module("B2"), Module("B3")])
    client = TestClient(main.create_app())

    first = client.get("/health/ready")
    second = client.get("/health/ready")

    assert first.status_code == 200
    assert first.json() == second.json()
    assert first.json()["ready"] is True
    assert probe_calls == ["B2", "B3"]
