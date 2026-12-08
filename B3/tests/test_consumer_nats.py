"""Durable consumption against a **real** NATS JetStream server.

The ``verify-database`` job starts a ``nats:2.10-alpine`` service next to
PostgreSQL (see ``.github/workflows/deploy-backend.yml``), so B3's durable
consumer can be exercised over the wire instead of against an in-process stand-in:
a message is published, pulled through a durable subscription, decoded by the same
``NatsEvaluationConsumer`` production code, and the ack/nak outcome is observed on
the server (``num_ack_pending``).

What this proves and what it does not:

* proves the JetStream round trip, the durable name, manual ack semantics and that
  a rejected (privacy-violating) envelope stays unacked and is redelivered;
* does **not** prove a DLQ subject configuration, because the dead-letter routing is
  an infrastructure concern owned by deployment (ADR-0006 §6); it proves the input
  to that routing — "the message is never acked", which is what lets JetStream
  exhaust ``max_deliver`` and move it on.

Without ``B3_TEST_NATS_URL`` (or ``NATS_URL``) the module skips, following the same
convention as the PostgreSQL tests: a missing dependency is reported, not faked.
"""

from __future__ import annotations

import asyncio
import json
import os
import uuid

import pytest
from sqlalchemy import select

from autograder_b3.events.consumer import (
    ConsumptionOutcome,
    EvaluationCompletedConsumer,
    NatsEvaluationConsumer,
)
from autograder_b3.infra.models import EventInbox
from autograder_b3.stats.service import statistics_for_versions

from .conftest import event_envelope

pytest.importorskip("nats")

NATS_URL = os.getenv("B3_TEST_NATS_URL") or os.getenv("NATS_URL")
SUBJECT = "autograder.v1.evaluation.completed"

pytestmark = pytest.mark.skipif(
    not NATS_URL, reason="需要真实 NATS：设置 B3_TEST_NATS_URL（CI 的 nats:2.10 服务）"
)


class _JetStreamScenario:
    """Create a private stream and durable name, then remove the stream."""

    def __init__(self) -> None:
        self.stream = f"B3TEST_{uuid.uuid4().hex[:10]}"
        self.durable = f"b3test_{uuid.uuid4().hex[:10]}"

    async def __aenter__(self) -> _JetStreamScenario:
        import nats

        self._connection = await nats.connect(NATS_URL)
        self._js = self._connection.jetstream()
        await self._js.add_stream(name=self.stream, subjects=[SUBJECT])
        return self

    async def __aexit__(self, *exc_info) -> None:
        try:
            await self._js.delete_stream(self.stream)
        finally:
            await self._connection.close()

    async def publish(self, body: bytes) -> None:
        await self._js.publish(SUBJECT, body)

    async def pull_one(self, timeout: float = 10.0):
        subscription = await self._js.pull_subscribe(
            SUBJECT, durable=self.durable, stream=self.stream
        )
        messages = await subscription.fetch(1, timeout=timeout)
        return messages[0] if messages else None

    async def ack_pending(self) -> int:
        info = await self._js.consumer_info(self.stream, self.durable)
        return info.num_ack_pending

    async def wait_ack_pending(self, expected: int, timeout: float = 5.0) -> int:
        """Poll until the server agrees: an ack is asynchronous on the wire."""
        import asyncio as _asyncio

        pending = await self.ack_pending()
        deadline = _asyncio.get_running_loop().time() + timeout
        while pending != expected and _asyncio.get_running_loop().time() < deadline:
            await _asyncio.sleep(0.05)
            pending = await self.ack_pending()
        return pending


def _driver(database, clock) -> NatsEvaluationConsumer:
    return NatsEvaluationConsumer(
        EvaluationCompletedConsumer(database, clock=clock),
        nats_url=NATS_URL,
        durable_name="b3-real-nats",
    )


def test_a_real_jetstream_delivery_is_acked_and_counted(
    database, settings, clock, clean_event_store
):
    version_id = uuid.uuid4()
    envelope = event_envelope(question_version_id=version_id, is_pass=True, score=90)
    driver = _driver(database, clock)

    async def scenario() -> ConsumptionOutcome:
        async with _JetStreamScenario() as js:
            await js.publish(json.dumps(envelope).encode("utf-8"))
            message = await js.pull_one()
            assert message is not None
            result = await driver.handle_message(message)
            assert await js.wait_ack_pending(0) == 0
            return result.outcome

    outcome = asyncio.run(scenario())

    assert outcome is ConsumptionOutcome.ACCEPTED
    with database.app_session() as session:
        rows = list(session.execute(select(EventInbox)).scalars())
    assert len(rows) == 1
    with database.app_session() as session:
        totals = statistics_for_versions(session, version_ids=[version_id])
    assert totals.attempt_count == 1
    assert totals.pass_count == 1


def test_a_forbidden_field_is_not_acked_and_is_redelivered(
    database, settings, clock, clean_event_store
):
    version_id = uuid.uuid4()
    envelope = event_envelope(
        question_version_id=version_id, extra_payload={"student_id": str(uuid.uuid4())}
    )
    driver = _driver(database, clock)

    async def scenario() -> tuple[ConsumptionOutcome, bool, int]:
        async with _JetStreamScenario() as js:
            await js.publish(json.dumps(envelope).encode("utf-8"))
            first = await js.pull_one()
            assert first is not None
            result = await driver.handle_message(first)
            # Not acked means JetStream still counts it as pending; nak makes the
            # redelivery immediate instead of waiting for ack_wait to expire.
            pending_after_reject = await js.ack_pending()
            await first.nak()
            redelivered = await js.pull_one()
            return result.outcome, redelivered is not None, pending_after_reject

    outcome, redelivered, pending = asyncio.run(scenario())

    assert outcome is ConsumptionOutcome.REJECTED
    assert pending == 1
    assert redelivered is True
    with database.app_session() as session:
        assert list(session.execute(select(EventInbox)).scalars()) == []
    with database.app_session() as session:
        totals = statistics_for_versions(session, version_ids=[version_id])
    assert totals.attempt_count == 0


def test_a_malformed_message_is_not_acked(database, settings, clock, clean_event_store):
    driver = _driver(database, clock)

    async def scenario() -> tuple[ConsumptionOutcome, int]:
        async with _JetStreamScenario() as js:
            await js.publish(b"{not json")
            message = await js.pull_one()
            assert message is not None
            result = await driver.handle_message(message)
            return result.outcome, await js.ack_pending()

    outcome, pending = asyncio.run(scenario())

    assert outcome is ConsumptionOutcome.REJECTED
    assert pending == 1
    with database.app_session() as session:
        assert list(session.execute(select(EventInbox)).scalars()) == []
