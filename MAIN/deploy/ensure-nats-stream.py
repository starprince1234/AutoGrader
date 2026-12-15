#!/usr/bin/env python3
"""Ensure the production NATS JetStream streams exist and stay inside the 0.25 GB ledger.

B2 publishes its outbox to `autograder.v1.*` and B3 consumes from the same subjects. The
stream topology is deployment infrastructure (RQ-B-4-20 assigns MQ operations to the
platform deployment, not to the producers): in production, a single wide `AUTOGRADER`
stream (`autograder.>`) carries domain events alongside `B4_DLQ` for consumer advisories,
sharing the 0.25 GB (`268_435_456` byte) resource ledger budget (224 MiB + 32 MiB).

This helper is idempotent and never deletes/recreates an existing stream. When an existing
stream matches its expected subjects, mutable settings (such as `max_bytes`, `discard`,
`retention`, and `allow_direct`) are converged in place via `update_stream`; a stream whose
subjects no longer match is rejected with `SystemExit` instead of rewriting topology.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from enum import Enum
import os
import sys
from typing import Any

import nats
from nats.js.api import DiscardPolicy, RetentionPolicy, StorageType, StreamConfig
from nats.js.errors import NotFoundError

DEFAULT_URL = "nats://127.0.0.1:25222"
LEDGER_MAX_BYTES = 268_435_456
AUTOGRADER_MAX_BYTES = 234_881_024
DLQ_MAX_BYTES = 33_554_432

STREAM = "AUTOGRADER"
SUBJECTS = ["autograder.>"]
DLQ_STREAM = "B4_DLQ"
DLQ_SUBJECTS = [
    "$JS.EVENT.ADVISORY.CONSUMER.MAX_DELIVERIES.>",
    "$JS.EVENT.ADVISORY.CONSUMER.MSG_TERMINATED.>",
]


@dataclass(frozen=True)
class StreamSpec:
    """Target production stream topology and resource ledger quota."""

    name: str
    subjects: tuple[str, ...]
    max_bytes: int
    retention: RetentionPolicy = RetentionPolicy.LIMITS
    storage: StorageType = StorageType.FILE
    discard: DiscardPolicy = DiscardPolicy.OLD
    num_replicas: int = 1
    allow_direct: bool = True


STREAM_SPECS: tuple[StreamSpec, ...] = (
    StreamSpec(
        name=STREAM,
        subjects=tuple(SUBJECTS),
        max_bytes=AUTOGRADER_MAX_BYTES,
    ),
    StreamSpec(
        name=DLQ_STREAM,
        subjects=tuple(DLQ_SUBJECTS),
        max_bytes=DLQ_MAX_BYTES,
    ),
)


def _enum_value(value: Any) -> str | None:
    if value is None:
        return None
    return str(value.value) if isinstance(value, Enum) else str(value)


def _new_stream_config(spec: StreamSpec) -> StreamConfig:
    return StreamConfig(
        name=spec.name,
        subjects=list(spec.subjects),
        retention=spec.retention,
        storage=spec.storage,
        discard=spec.discard,
        max_bytes=spec.max_bytes,
        num_replicas=spec.num_replicas,
        allow_direct=spec.allow_direct,
    )


def _needs_update(current: StreamConfig, spec: StreamSpec) -> bool:
    return (
        current.max_bytes != spec.max_bytes
        or _enum_value(current.discard) != spec.discard.value
        or _enum_value(current.retention) != spec.retention.value
        or bool(current.allow_direct) is not spec.allow_direct
        or current.num_replicas != spec.num_replicas
    )


async def _converge_stream(jetstream: Any, spec: StreamSpec) -> str:
    try:
        info = await jetstream.stream_info(spec.name)
    except NotFoundError:
        await jetstream.add_stream(config=_new_stream_config(spec))
        print(
            f"[autograder-deploy] event stream {spec.name} created for "
            f"{list(spec.subjects)} (max_bytes={spec.max_bytes})"
        )
        return "created"

    current = info.config
    configured = list(current.subjects or [])
    if sorted(configured) != sorted(spec.subjects):
        raise SystemExit(
            f"[autograder-deploy] event stream {spec.name} has subjects {configured}, "
            f"expected {list(spec.subjects)}; refusing to rewrite an existing stream"
        )
    if current.storage is not None and _enum_value(current.storage) != spec.storage.value:
        raise SystemExit(
            f"[autograder-deploy] event stream {spec.name} has storage "
            f"{_enum_value(current.storage)!r}, expected {spec.storage.value!r}; "
            "storage type cannot be changed in place without recreating the stream"
        )
    if not _needs_update(current, spec):
        print(
            f"[autograder-deploy] event stream {spec.name} already converged "
            f"(max_bytes={spec.max_bytes})"
        )
        return "unchanged"

    updated = current.evolve(
        name=spec.name,
        subjects=configured,
        max_bytes=spec.max_bytes,
        discard=spec.discard,
        retention=spec.retention,
        num_replicas=spec.num_replicas,
        allow_direct=spec.allow_direct,
        storage=current.storage if current.storage is not None else spec.storage,
    )
    await jetstream.update_stream(config=updated)
    print(
        f"[autograder-deploy] event stream {spec.name} updated in place "
        f"(max_bytes={spec.max_bytes})"
    )
    return "updated"


async def ensure_streams(jetstream: Any) -> dict[str, str]:
    """Converge all production streams in place and verify measured storage vs ledger."""
    outcomes: dict[str, str] = {}
    for spec in STREAM_SPECS:
        outcomes[spec.name] = await _converge_stream(jetstream, spec)

    measured: list[tuple[StreamSpec, int, int, int]] = []
    for spec in STREAM_SPECS:
        info = await jetstream.stream_info(spec.name)
        stored_bytes = int(info.state.bytes)
        messages = int(info.state.messages)
        quota_bytes = -1 if info.config.max_bytes is None else int(info.config.max_bytes)
        measured.append((spec, stored_bytes, messages, quota_bytes))
        share = stored_bytes / LEDGER_MAX_BYTES * 100
        print(
            f"[autograder-deploy] {spec.name}: stored={stored_bytes} bytes "
            f"messages={messages} quota={quota_bytes} ledger_share={share:.2f}%"
        )

    total_stored = sum(stored for _spec, stored, _messages, _quota in measured)
    total_quota = sum(quota for _spec, _stored, _messages, quota in measured)
    total_share = total_stored / LEDGER_MAX_BYTES * 100
    print(
        f"[autograder-deploy] total stored={total_stored} bytes of the "
        f"{LEDGER_MAX_BYTES} byte ledger line ({total_share:.2f}%)"
    )

    if total_quota != LEDGER_MAX_BYTES:
        raise SystemExit(
            f"[autograder-deploy] total JetStream quota is {total_quota} bytes, "
            f"expected {LEDGER_MAX_BYTES}"
        )
    for spec, _stored, _messages, quota_bytes in measured:
        if quota_bytes != spec.max_bytes:
            raise SystemExit(
                f"[autograder-deploy] event stream {spec.name} has quota={quota_bytes} "
                f"bytes, expected {spec.max_bytes}"
            )
    if total_stored > total_quota:
        raise SystemExit(
            f"[autograder-deploy] total JetStream stored={total_stored} bytes exceeds "
            f"quota={total_quota} bytes"
        )
    return outcomes


async def ensure_stream(url: str) -> None:
    client = await nats.connect(url, connect_timeout=10, max_reconnect_attempts=2)
    try:
        jetstream = client.jetstream()
        await ensure_streams(jetstream)
    finally:
        await client.close()


def main() -> int:
    url = os.environ.get("B4_NATS_URL") or os.environ.get("NATS_URL") or DEFAULT_URL
    asyncio.run(ensure_stream(url))
    return 0


if __name__ == "__main__":
    sys.exit(main())
