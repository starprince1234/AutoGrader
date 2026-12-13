"""RQ-B-4-99: structured JSON logs, correlation identifiers and mandatory redaction."""

from __future__ import annotations

import json
import logging
import uuid

from autograder_b4.logging import (
    REDACTED,
    RedactingJsonFormatter,
    bind_context,
    parse_traceparent,
    redact_text,
    redact_value,
    request_identifiers,
    reset_context,
)


def _record(message: str, **extra) -> logging.LogRecord:
    record = logging.LogRecord(
        name="autograder_b4.test", level=logging.INFO, pathname=__file__, lineno=1,
        msg=message, args=(), exc_info=None,
    )
    for key, value in extra.items():
        setattr(record, key, value)
    return record


def _render(
    record: logging.LogRecord,
    *,
    request_id=None,
    correlation_id=None,
    user_id=None,
) -> dict:
    tokens = bind_context(
        request_id=request_id, correlation_id=correlation_id, user_id=user_id
    )
    try:
        return json.loads(RedactingJsonFormatter().format(record))
    finally:
        reset_context(tokens)


def test_log_line_is_json_with_the_producer_and_correlation_fields() -> None:
    payload = _render(
        _record("auth.session.created", event="auth.session.created"),
        request_id="req-1",
        correlation_id=str(uuid.uuid4()),
        user_id=str(uuid.uuid4()),
    )
    assert payload["producer"] == "B4"
    assert payload["level"] == "INFO"
    assert payload["request_id"] == "req-1"
    assert payload["correlation_id"]
    assert payload["user_id"]
    assert payload["event"] == "auth.session.created"
    assert payload["message"] == "auth.session.created"


def test_log_records_are_single_line_json() -> None:
    """A multi-line record would break line-oriented log shippers."""
    rendered = RedactingJsonFormatter().format(
        _record("multi\nline\nmessage", event="probe")
    )
    assert "\n" not in rendered
    assert json.loads(rendered)["message"] == "multi\nline\nmessage"


def test_password_and_token_fields_are_redacted() -> None:
    payload = _render(
        _record(
            "login",
            password="correct horse battery staple",
            access_token="eyJhbGciOiJFZERTQSJ9.abcdefgh.ijklmnop",
            refresh_token="opaque-refresh-value",
            authorization="Bearer abcdefghijklmnop",
        )
    )
    for key in ("password", "access_token", "refresh_token", "authorization"):
        assert payload[key] == REDACTED, key


def test_pii_fields_are_redacted() -> None:
    payload = _render(
        _record(
            "roster",
            email="student@example.edu",
            display_name="张三",
            student_number="20230001",
        )
    )
    assert payload["email"] == REDACTED
    assert payload["display_name"] == REDACTED
    assert payload["student_number"] == REDACTED


def test_connection_strings_are_redacted() -> None:
    dsn = "postgresql+psycopg://autograder_b4:change-me@localhost:55432/autograder"
    payload = _render(_record("probe", database_url=dsn))
    assert payload["database_url"] == REDACTED
    # A DSN embedded in free text must not survive either.
    assert "change-me" not in redact_text(f"connecting with {dsn} failed")


def test_jwt_and_bearer_in_free_text_are_redacted() -> None:
    jwt = "eyJhbGciOiJFZERTQSJ9.cGF5bG9hZA.c2lnbmF0dXJl"
    assert jwt not in redact_text(f"token was {jwt}")
    assert "abcdefghijkl" not in redact_text("Authorization: Bearer abcdefghijklmnopqrst")


def test_nested_structures_are_redacted_recursively() -> None:
    redacted = redact_value(
        {
            "outer": {"password": "hunter2", "user_id": "1b4e28ba-2fa1-11d2-883f-0016d3cca427"},
            "items": [{"refresh_token": "opaque"}],
        }
    )
    assert redacted["outer"]["password"] == REDACTED
    assert redacted["outer"]["user_id"] == "1b4e28ba-2fa1-11d2-883f-0016d3cca427"
    assert redacted["items"][0]["refresh_token"] == REDACTED


def test_identifiers_and_uuids_are_not_redacted() -> None:
    payload = _render(
        _record(
            "roster.import.committed",
            roster_import_id="0b0f4d5e-1c2b-4a3d-9e8f-7a6b5c4d3e2f",
            course_id="0b0f4d5e-1c2b-4a3d-9e8f-7a6b5c4d3e20",
            accepted_rows=47,
        )
    )
    assert payload["roster_import_id"].startswith("0b0f4d5e")
    assert payload["accepted_rows"] == 47


def test_binary_payload_is_described_not_dumped() -> None:
    payload = _render(_record("upload", content=b"\x00\x01\x02secret"))
    assert payload["content"] == "<9 bytes>"


def test_traceparent_becomes_the_correlation_id() -> None:
    trace_id = "4bf92f3577b34da6a3ce929d0e0e4736"
    parsed = parse_traceparent(f"00-{trace_id}-00f067aa0ba902b7-01")
    assert str(parsed) == "4bf92f35-77b3-4da6-a3ce-929d0e0e4736"


def test_invalid_traceparent_is_ignored_rather_than_trusted() -> None:
    assert parse_traceparent("garbage") is None
    assert parse_traceparent(None) is None
    assert parse_traceparent("00-" + "0" * 32 + "-00f067aa0ba902b7-01") is None
    assert parse_traceparent("ff-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01") is None


def test_request_identifiers_are_generated_when_absent() -> None:
    request_id, correlation_id = request_identifiers(None, None)
    assert uuid.UUID(request_id)
    assert isinstance(correlation_id, uuid.UUID)
    given_id, given_correlation = request_identifiers(
        "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01", "caller-supplied"
    )
    assert given_id == "caller-supplied"
    assert str(given_correlation) == "4bf92f35-77b3-4da6-a3ce-929d0e0e4736"


def test_request_identifiers_prefer_valid_correlation_id_header() -> None:
    explicit_corr = uuid.uuid4()
    trace_id = "4bf92f3577b34da6a3ce929d0e0e4736"
    req_id, corr = request_identifiers(
        f"00-{trace_id}-00f067aa0ba902b7-01",
        "req-123",
        f"  {str(explicit_corr).upper()}  ",
    )
    assert req_id == "req-123"
    assert corr == explicit_corr

    # Invalid X-Correlation-ID is ignored and falls back to traceparent
    req_id2, corr2 = request_identifiers(
        f"00-{trace_id}-00f067aa0ba902b7-01",
        "req-456",
        "not-a-uuid",
    )
    assert req_id2 == "req-456"
    assert str(corr2) == "4bf92f35-77b3-4da6-a3ce-929d0e0e4736"


def test_problem_bind_request_context_uses_x_correlation_id() -> None:
    from starlette.requests import Request

    from autograder_b4.api.problem import bind_request_context
    from autograder_b4.logging import current_correlation_id, current_request_id, reset_context

    req_id = str(uuid.uuid4())
    corr_id = str(uuid.uuid4())
    request = Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/api/v1/probe",
            "headers": [
                (b"x-request-id", req_id.encode("ascii")),
                (b"x-correlation-id", corr_id.encode("ascii")),
                (b"traceparent", b"00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"),
            ],
        }
    )
    tokens = bind_request_context(request)
    try:
        assert request.state.request_id == req_id
        assert request.state.correlation_id == corr_id
        assert current_request_id() == req_id
        assert current_correlation_id() == corr_id
    finally:
        reset_context(tokens)


def test_attach_host_log_sink_delivers_ops_events_with_structured_module_logging(
    monkeypatch,
) -> None:
    import autograder_host.logs as host_logs
    import autograder_host.logs.sink as sink_mod
    from autograder_host.logs.sink import SinkHandler, reset_log_sink_for_tests

    from autograder_b4.logging import (
        attach_host_log_sink,
        get_logger,
        log_operation,
        structured_module_logging,
    )

    reset_log_sink_for_tests()
    captured: list[dict] = []
    real_attach = sink_mod.attach_log_sink
    observed_sinks: list[SinkHandler] = []

    def fake_attach(*, process: str = "host", **kwargs) -> SinkHandler:
        if sink_mod._GLOBAL_SINK is None:
            sink_mod._GLOBAL_SINK = SinkHandler(
                process=process,
                capacity=32,
                batch_size=10,
                flush_interval=0.05,
                write_fn=captured.extend,
            )
        sink = real_attach(process=process)
        observed_sinks.append(sink)
        return sink

    monkeypatch.setattr(host_logs, "attach_log_sink", fake_attach)
    try:
        with attach_host_log_sink(process="b4-migration"), structured_module_logging():
            # structured_module_logging sets autograder_b4.propagate = False;
            # SinkHandler must still receive ops.migration.* via the autograder_b4 logger.
            assert logging.getLogger("autograder_b4").propagate is False
            log_operation(
                get_logger("ops.migration"),
                "ops.migration.applied",
                from_revision="0001",
                requested_revision="0002",
                result_revision="0002",
                duration_ms=12,
            )

        assert [row["event"] for row in captured] == ["ops.migration.applied"]
        assert captured[0]["producer"] == "B4"
        assert captured[0]["fields"]["duration_ms"] == 12
        assert sink_mod.get_active_sink() is None
        assert len(observed_sinks) == 1

        captured.clear()
        with attach_host_log_sink(process="b4-backup"):
            log_operation(
                get_logger("ops.backup"),
                "ops.backup.completed",
                schema="b4",
                bytes_written=1024,
                duration_ms=5,
            )

        assert any(row["event"] == "ops.backup.completed" for row in captured)
        assert captured[0]["producer"] == "B4"
        assert sink_mod.get_active_sink() is None
    finally:
        reset_log_sink_for_tests()


def test_attach_host_log_sink_degrades_gracefully_without_config_or_host(
    monkeypatch,
) -> None:
    import sys
    from pathlib import Path

    import autograder_host.logs as host_logs
    from autograder_host.logs.sink import get_active_sink, reset_log_sink_for_tests

    from autograder_b4.logging import attach_host_log_sink, get_logger, log_operation

    reset_log_sink_for_tests()
    monkeypatch.delenv("LOGS_WRITER_DATABASE_URL", raising=False)
    monkeypatch.setenv(
        "LOGS_DB_ENV_FILE",
        str(Path(__file__).resolve().parent / "__missing_logs_db__.env"),
    )

    # 1. No DB URL / db.env: silently degrades to disabled no-op and cleans up
    ran = False
    with attach_host_log_sink(process="b4-migration"):
        log_operation(get_logger("ops.migration"), "ops.migration.applied", duration_ms=1)
        ran = True
    assert ran is True
    assert get_active_sink() is None

    # 2. Raising attach_log_sink / flush / close never blocks CLI
    class BrokenSink:
        def flush(self) -> None:
            raise RuntimeError("flush failed")

        def close(self) -> None:
            raise RuntimeError("close failed")

    monkeypatch.setattr(host_logs, "attach_log_sink", lambda **kwargs: BrokenSink())
    with attach_host_log_sink(process="b4-backup"):
        pass

    monkeypatch.setattr(
        host_logs, "attach_log_sink", lambda **kwargs: (_ for _ in ()).throw(OSError("down"))
    )
    with attach_host_log_sink(process="b4-backup"):
        pass

    # 3. autograder_host not installed (ImportError)
    monkeypatch.setitem(sys.modules, "autograder_host.logs", None)
    with attach_host_log_sink(process="b4-migration"):
        log_operation(get_logger("ops.migration"), "ops.migration.applied", duration_ms=2)


def test_credentials_never_reach_a_log_line_through_a_handler(
    client, factory, caplog
) -> None:
    """The end-to-end version: sign in and grep the captured log for the secret."""
    import logging as logging_module

    factory.user(username="logprobe", password="unique-probe-secret-value")
    with caplog.at_level(logging_module.DEBUG):
        response = client.post(
            "/api/v1/auth/session",
            json={"username": "logprobe", "password": "unique-probe-secret-value"},
        )
    assert response.status_code == 200, response.text
    refresh_token = response.cookies.get("autograder_refresh")
    access_token = response.json()["access_token"]

    captured = "\n".join(
        RedactingJsonFormatter().format(record) if isinstance(record, logging_module.LogRecord)
        else str(record)
        for record in caplog.records
    ) + caplog.text
    assert "unique-probe-secret-value" not in captured
    assert access_token not in captured
    if refresh_token:
        assert refresh_token not in captured
