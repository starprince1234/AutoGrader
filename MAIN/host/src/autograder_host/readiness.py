"""Readiness snapshot with a short time-to-live.

``/health/ready`` is a probe endpoint: orchestrators, the deployment checker and
operators poll it on a timer, and every call re-probes PostgreSQL, NATS, the
mail intake path and each loaded module. On the 1 vCPU host that made the
endpoint's latency a function of the caller count — ten concurrent probes
measured P50 10.62 s, because each one ran its own full probe round.

The snapshot keeps the meaning of the endpoint ("is the deployment ready
*now*") while bounding the work: at most one refresh per TTL window, and
concurrent callers share the refresh in progress instead of queueing their own.
A TTL of a couple of seconds is the same order as any sensible probe interval,
so the answer a caller gets is never staler than the interval it asked at.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Sequence

DEFAULT_TTL_SECONDS = 2.5
ENV_VAR = "HOST_READINESS_TTL_SECONDS"


def ttl_from_environment(environ: dict[str, str]) -> float:
    """Parse the TTL, defaulting on absence and rejecting negative values."""
    raw = environ.get(ENV_VAR)
    if raw is None or raw.strip() == "":
        return DEFAULT_TTL_SECONDS
    try:
        value = float(raw)
    except ValueError:
        return DEFAULT_TTL_SECONDS
    return max(0.0, value)


class ReadinessSnapshot[T]:
    """Single-flight, TTL-bounded cache around a readiness loader.

    ``ttl_seconds == 0`` disables caching (every read refreshes), which is what
    the deployment checker and the tests that assert on probe counts want.
    """

    def __init__(
        self,
        ttl_seconds: float = DEFAULT_TTL_SECONDS,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if ttl_seconds < 0:
            raise ValueError("ttl_seconds must not be negative")
        self._ttl = ttl_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._value: Sequence[T] | None = None
        self._taken_at = 0.0
        self._refreshes = 0

    @property
    def ttl_seconds(self) -> float:
        return self._ttl

    @property
    def refreshes(self) -> int:
        """How many times the loader actually ran (used by the tests)."""
        with self._lock:
            return self._refreshes

    def read(self, loader: Callable[[], Sequence[T]]) -> Sequence[T]:
        now = self._clock()
        value = self._value
        if value is not None and (now - self._taken_at) < self._ttl:
            return value
        # Only one caller refreshes; the others wait here and then re-use the
        # value it produced, so N concurrent probes cost one probe round.
        with self._lock:
            now = self._clock()
            if self._value is not None and (now - self._taken_at) < self._ttl:
                return self._value
            loaded = loader()
            self._value = loaded
            self._taken_at = self._clock()
            self._refreshes += 1
            return loaded
