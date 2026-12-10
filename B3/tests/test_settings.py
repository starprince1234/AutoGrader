"""Settings precedence for the standalone statistics consumer.

The production runtime environment only carries the module-prefixed names
(``B3_DATABASE_URL`` …) because the composition host maps them onto the plain names it
hands each module (ADR-0008). The consumer runs *outside* the host, so it has to resolve
them itself; these cases pin that behaviour down without a database.
"""

from __future__ import annotations

from autograder_b3.config import (
    DEFAULT_DATABASE_URL,
    DEFAULT_PROTECTED_DATABASE_URL,
    Settings,
)

PLAIN_DB = "postgresql+psycopg://plain-role@127.0.0.1:5432/autograder"
PREFIXED_DB = "postgresql+psycopg://b3-app-role@127.0.0.1:5432/autograder"
PLAIN_PROTECTED = "postgresql+psycopg://plain-protected@127.0.0.1:5432/autograder"
PREFIXED_PROTECTED = "postgresql+psycopg://b3-internal-role@127.0.0.1:5432/autograder"


def test_plain_names_win_when_both_are_present() -> None:
    """The host's mapping and single-module deployments keep their existing meaning."""
    settings = Settings.from_env(
        {
            "DATABASE_URL": PLAIN_DB,
            "B3_DATABASE_URL": PREFIXED_DB,
            "DATABASE_PROTECTED_URL": PLAIN_PROTECTED,
            "B3_DATABASE_PROTECTED_URL": PREFIXED_PROTECTED,
            "NATS_URL": "nats://plain:4222",
            "B3_NATS_URL": "nats://prefixed:4222",
        }
    )

    assert settings.database_url == PLAIN_DB
    assert settings.protected_database_url == PLAIN_PROTECTED
    assert settings.nats_url == "nats://plain:4222"


def test_prefixed_names_fill_in_for_a_standalone_process() -> None:
    settings = Settings.from_env(
        {
            "B3_DATABASE_URL": PREFIXED_DB,
            "B3_DATABASE_PROTECTED_URL": PREFIXED_PROTECTED,
            "B3_NATS_URL": "nats://prefixed:4222",
        }
    )

    assert settings.database_url == PREFIXED_DB
    assert settings.protected_database_url == PREFIXED_PROTECTED
    assert settings.nats_url == "nats://prefixed:4222"


def test_defaults_apply_when_neither_name_is_configured() -> None:
    settings = Settings.from_env({})

    assert settings.database_url == DEFAULT_DATABASE_URL
    assert settings.protected_database_url == DEFAULT_PROTECTED_DATABASE_URL
    assert settings.nats_url is None
