"""Unit tests for `MAIN/deploy/ensure-nats-stream.py` using a stub JetStream."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest
from nats.js.api import DiscardPolicy, RetentionPolicy, StorageType, StreamConfig, StreamInfo, StreamState
from nats.js.errors import NotFoundError

SCRIPT_PATH = Path(__file__).resolve().parents[2] / "deploy" / "ensure-nats-stream.py"


def _load_script():
    spec = importlib.util.spec_from_file_location("ensure_nats_stream", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _roundtrip_config(config: StreamConfig) -> StreamConfig:
    payload = json.loads(json.dumps(config.as_dict()))
    return StreamConfig.from_response(payload)


class StubJetStream:
    """In-memory stand-in for `nats.js.JetStreamContext`."""

    def __init__(self, *, ignore_update_quota: bool = False) -> None:
        self.streams: dict[str, StreamInfo] = {}
        self.add_calls: list[StreamConfig] = []
        self.update_calls: list[StreamConfig] = []
        self.delete_calls: list[str] = []
        self.info_calls: list[str] = []
        self.ignore_update_quota = ignore_update_quota

    def seed(self, config: StreamConfig, *, messages: int = 0, stored_bytes: int = 0) -> None:
        assert config.name is not None
        self.streams[config.name] = StreamInfo(
            config=config,
            state=StreamState(
                messages=messages,
                bytes=stored_bytes,
                first_seq=1 if messages else 0,
                last_seq=messages,
                consumer_count=0,
            ),
        )

    async def stream_info(self, name: str) -> StreamInfo:
        self.info_calls.append(name)
        if name not in self.streams:
            raise NotFoundError()
        return self.streams[name]

    async def add_stream(self, config: StreamConfig | None = None, **params: Any) -> StreamInfo:
        if config is None:
            config = StreamConfig()
        config = config.evolve(**params)
        assert config.name is not None
        persisted = _roundtrip_config(config)
        self.add_calls.append(persisted)
        info = StreamInfo(
            config=persisted,
            state=StreamState(messages=0, bytes=0, first_seq=0, last_seq=0, consumer_count=0),
        )
        self.streams[config.name] = info
        return info

    async def update_stream(self, config: StreamConfig | None = None, **params: Any) -> StreamInfo:
        if config is None:
            config = StreamConfig()
        config = config.evolve(**params)
        assert config.name is not None
        if config.name not in self.streams:
            raise NotFoundError()
        persisted = _roundtrip_config(config)
        if self.ignore_update_quota:
            persisted = persisted.evolve(max_bytes=-1)
        self.update_calls.append(persisted)
        existing_state = self.streams[config.name].state
        info = StreamInfo(config=persisted, state=existing_state)
        self.streams[config.name] = info
        return info

    async def delete_stream(self, name: str) -> bool:
        self.delete_calls.append(name)
        raise AssertionError(f"delete_stream({name!r}) must never be called")


def test_creates_both_streams_on_blank_broker(capsys: pytest.CaptureFixture[str]) -> None:
    module = _load_script()
    jetstream = StubJetStream()

    outcomes = asyncio.run(module.ensure_streams(jetstream))

    assert outcomes == {"AUTOGRADER": "created", "B4_DLQ": "created"}
    assert [cfg.name for cfg in jetstream.add_calls] == ["AUTOGRADER", "B4_DLQ"]
    assert jetstream.update_calls == []
    assert jetstream.delete_calls == []

    autograder = jetstream.streams["AUTOGRADER"].config
    dlq = jetstream.streams["B4_DLQ"].config
    assert autograder.subjects == ["autograder.>"]
    assert autograder.max_bytes == 234_881_024
    assert autograder.retention == RetentionPolicy.LIMITS.value
    assert autograder.storage == StorageType.FILE.value
    assert autograder.discard == DiscardPolicy.OLD.value
    assert autograder.num_replicas == 1
    assert autograder.allow_direct is True

    assert dlq.subjects == [
        "$JS.EVENT.ADVISORY.CONSUMER.MAX_DELIVERIES.>",
        "$JS.EVENT.ADVISORY.CONSUMER.MSG_TERMINATED.>",
    ]
    assert dlq.max_bytes == 33_554_432
    assert dlq.retention == RetentionPolicy.LIMITS.value
    assert dlq.storage == StorageType.FILE.value
    assert dlq.discard == DiscardPolicy.OLD.value
    assert dlq.num_replicas == 1
    assert dlq.allow_direct is True
    assert autograder.max_bytes + dlq.max_bytes == 268_435_456

    assert jetstream.info_calls.count("AUTOGRADER") == 2
    assert jetstream.info_calls.count("B4_DLQ") == 2

    stdout = capsys.readouterr().out
    assert "AUTOGRADER: stored=0 bytes messages=0 quota=234881024 ledger_share=0.00%" in stdout
    assert "B4_DLQ: stored=0 bytes messages=0 quota=33554432 ledger_share=0.00%" in stdout
    assert "total stored=0 bytes of the 268435456 byte ledger line (0.00%)" in stdout


def test_converges_legacy_unbounded_autograder_in_place_without_deletion(
    capsys: pytest.CaptureFixture[str],
) -> None:
    module = _load_script()
    jetstream = StubJetStream()
    legacy_config = StreamConfig.from_response(
        {
            "name": "AUTOGRADER",
            "description": "legacy production stream",
            "subjects": ["autograder.>"],
            "retention": "limits",
            "storage": "file",
            "discard": "old",
            "max_bytes": -1,
            "num_replicas": 1,
            "duplicate_window": 120_000_000_000,
            "allow_direct": False,
        }
    )
    jetstream.seed(legacy_config, messages=42, stored_bytes=134_217_728)

    outcomes = asyncio.run(module.ensure_streams(jetstream))

    assert outcomes == {"AUTOGRADER": "updated", "B4_DLQ": "created"}
    assert jetstream.delete_calls == []
    assert [cfg.name for cfg in jetstream.update_calls] == ["AUTOGRADER"]
    assert [cfg.name for cfg in jetstream.add_calls] == ["B4_DLQ"]

    updated = jetstream.streams["AUTOGRADER"].config
    assert updated.max_bytes == 234_881_024
    assert updated.allow_direct is True
    assert updated.retention == RetentionPolicy.LIMITS.value
    assert updated.storage == StorageType.FILE.value
    assert updated.discard == DiscardPolicy.OLD.value
    assert updated.num_replicas == 1
    assert updated.description == "legacy production stream"
    assert updated.duplicate_window == 120.0
    assert jetstream.streams["AUTOGRADER"].state.messages == 42
    assert jetstream.streams["AUTOGRADER"].state.bytes == 134_217_728

    dlq = jetstream.streams["B4_DLQ"].config
    assert dlq.max_bytes == 33_554_432

    stdout = capsys.readouterr().out
    assert (
        "AUTOGRADER: stored=134217728 bytes messages=42 quota=234881024 ledger_share=50.00%"
        in stdout
    )
    assert "B4_DLQ: stored=0 bytes messages=0 quota=33554432 ledger_share=0.00%" in stdout
    assert "total stored=134217728 bytes of the 268435456 byte ledger line (50.00%)" in stdout


def test_already_converged_streams_skip_mutations_and_report_usage(
    capsys: pytest.CaptureFixture[str],
) -> None:
    module = _load_script()
    jetstream = StubJetStream()
    jetstream.seed(
        StreamConfig.from_response(
            {
                "name": "AUTOGRADER",
                "subjects": ["autograder.>"],
                "retention": "limits",
                "storage": "file",
                "discard": "old",
                "max_bytes": 234_881_024,
                "num_replicas": 1,
                "allow_direct": True,
            }
        ),
        messages=10,
        stored_bytes=4096,
    )
    jetstream.seed(
        StreamConfig.from_response(
            {
                "name": "B4_DLQ",
                "subjects": [
                    "$JS.EVENT.ADVISORY.CONSUMER.MSG_TERMINATED.>",
                    "$JS.EVENT.ADVISORY.CONSUMER.MAX_DELIVERIES.>",
                ],
                "retention": "limits",
                "storage": "file",
                "discard": "old",
                "max_bytes": 33_554_432,
                "num_replicas": 1,
                "allow_direct": True,
            }
        ),
        messages=1,
        stored_bytes=512,
    )

    outcomes = asyncio.run(module.ensure_streams(jetstream))

    assert outcomes == {"AUTOGRADER": "unchanged", "B4_DLQ": "unchanged"}
    assert jetstream.add_calls == []
    assert jetstream.update_calls == []
    assert jetstream.delete_calls == []

    stdout = capsys.readouterr().out
    assert "AUTOGRADER: stored=4096 bytes messages=10 quota=234881024" in stdout
    assert "B4_DLQ: stored=512 bytes messages=1 quota=33554432" in stdout
    assert "total stored=4608 bytes of the 268435456 byte ledger line" in stdout


@pytest.mark.parametrize(
    ("stream_name", "conflicting_subjects"),
    [
        ("AUTOGRADER", ["autograder.v1.>"]),
        ("B4_DLQ", ["$JS.EVENT.ADVISORY.CONSUMER.MAX_DELIVERIES.>"]),
    ],
)
def test_subject_conflict_raises_system_exit(
    stream_name: str,
    conflicting_subjects: list[str],
) -> None:
    module = _load_script()
    jetstream = StubJetStream()
    jetstream.seed(
        StreamConfig.from_response(
            {
                "name": stream_name,
                "subjects": conflicting_subjects,
                "retention": "limits",
                "storage": "file",
                "discard": "old",
                "max_bytes": 234_881_024,
                "num_replicas": 1,
                "allow_direct": True,
            }
        )
    )

    with pytest.raises(SystemExit, match="refusing to rewrite"):
        asyncio.run(module.ensure_streams(jetstream))

    assert jetstream.update_calls == []
    assert jetstream.delete_calls == []


def test_post_convergence_rejects_stored_over_ledger_quota() -> None:
    module = _load_script()
    jetstream = StubJetStream()
    jetstream.seed(
        StreamConfig.from_response(
            {
                "name": "AUTOGRADER",
                "subjects": ["autograder.>"],
                "retention": "limits",
                "storage": "file",
                "discard": "old",
                "max_bytes": 234_881_024,
                "num_replicas": 1,
                "allow_direct": True,
            }
        ),
        messages=999,
        stored_bytes=270_000_000,
    )

    with pytest.raises(SystemExit, match="exceeds quota"):
        asyncio.run(module.ensure_streams(jetstream))


def test_post_convergence_rejects_unbounded_quota_after_update() -> None:
    module = _load_script()
    jetstream = StubJetStream(ignore_update_quota=True)
    jetstream.seed(
        StreamConfig.from_response(
            {
                "name": "AUTOGRADER",
                "subjects": ["autograder.>"],
                "retention": "limits",
                "storage": "file",
                "discard": "old",
                "max_bytes": -1,
                "num_replicas": 1,
                "allow_direct": False,
            }
        )
    )

    with pytest.raises(SystemExit, match="268435456"):
        asyncio.run(module.ensure_streams(jetstream))


def test_ensure_stream_closes_client_and_prints_ledger_summary(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    module = _load_script()
    jetstream = StubJetStream()
    state = {"closed": False, "url": None}

    class StubClient:
        def jetstream(self) -> StubJetStream:
            return jetstream

        async def close(self) -> None:
            state["closed"] = True

    async def fake_connect(url: str, **_kwargs: Any) -> StubClient:
        state["url"] = url
        return StubClient()

    monkeypatch.setattr(module.nats, "connect", fake_connect)

    asyncio.run(module.ensure_stream("nats://127.0.0.1:25222"))

    assert state["url"] == "nats://127.0.0.1:25222"
    assert state["closed"] is True
    assert "268435456" in capsys.readouterr().out
