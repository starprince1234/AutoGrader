"""IMAP **over TLS**：客户端与进程内夹具都走真实 TLS 握手。

`tests/imap_fixture.py` 一直说真话：它说 IMAP4rev1、走真实 socket、真实协议行，但**没有 TLS**。
这组测试补上那一段——同一份夹具加一个 `ssl.SSLContext` 就变成隐式 TLS 服务器，客户端仍是被测
实现 `ImapMailboxClient`（stdlib `imaplib.IMAP4_SSL`），因此验证的是：

* 客户端真的发起 TLS 握手并把会话跑起来（登录、SELECT、UID SEARCH、UID FETCH）；
* 证书与主机名**确实被校验**：不给 CA 文件时，用系统信任库连自签服务器必须失败；
* `B2_IMAP_SSL_CA_FILE` 只替换信任锚，不提供“跳过校验”的开关。

证书是 `tests/fixtures/tls/` 里的**测试专用**自签证书（localhost / 127.0.0.1），不用于任何部署。
"""

from __future__ import annotations

import ssl
from pathlib import Path

import pytest

from autograder_b2.config import ConfigurationError, ImapSettings, load_imap_settings
from autograder_b2.intake.imap import ImapMailboxClient, ImapProtocolError

from .imap_fixture import FixtureMessage, ImapFixtureServer

CERT = Path(__file__).parent / "fixtures" / "tls" / "server.crt"
KEY = Path(__file__).parent / "fixtures" / "tls" / "server.key"

RAW_MESSAGE = (
    b"From: student@example.edu\r\n"
    b"To: inbox@example.edu\r\n"
    b"Subject: [AG] homework\r\n"
    b"Message-ID: <tls-1@example.edu>\r\n"
    b"MIME-Version: 1.0\r\n"
    b"Content-Type: multipart/mixed; boundary=b1\r\n"
    b"\r\n"
    b"--b1\r\n"
    b"Content-Type: text/plain; charset=utf-8\r\n"
    b"\r\n"
    b"attached\r\n"
    b"--b1\r\n"
    b"Content-Type: text/plain; name=1.txt\r\n"
    b"Content-Disposition: attachment; filename=1.txt\r\n"
    b"Content-Transfer-Encoding: base64\r\n"
    b"\r\n"
    b"ZWNobyBoZWxsbwo=\r\n"
    b"--b1--\r\n"
)


def _server_context() -> ssl.SSLContext:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certfile=CERT, keyfile=KEY)
    return context


def _settings(port: int, *, ca_file: Path | None) -> ImapSettings:
    return ImapSettings(
        host="localhost",
        port=port,
        username="student",
        password="secret",
        mailbox="INBOX",
        use_ssl=True,
        max_messages_per_pull=10,
        max_message_bytes=1024 * 1024,
        timeout_seconds=10.0,
        ssl_ca_file=str(ca_file) if ca_file is not None else None,
    )


def test_the_tls_session_covers_login_select_search_and_fetch() -> None:
    messages = [FixtureMessage(uid=1, raw=RAW_MESSAGE)]
    with ImapFixtureServer(messages=messages, ssl_context=_server_context()) as server:
        client = ImapMailboxClient(_settings(server.port, ca_file=CERT))
        with client:
            assert client.select() == server.uidvalidity
            assert client.search_all_uids() == (1,)
            assert client.fetch_message(1) == RAW_MESSAGE
        assert server.accepted_connections == 1


def test_a_server_without_a_trusted_certificate_is_rejected() -> None:
    messages = [FixtureMessage(uid=1, raw=RAW_MESSAGE)]
    with ImapFixtureServer(messages=messages, ssl_context=_server_context()) as server:
        client = ImapMailboxClient(_settings(server.port, ca_file=None))
        with pytest.raises(ImapProtocolError):
            client.connect()
        # 握手失败不算一次可用连接：夹具只统计完成握手的会话。
        assert server.accepted_connections == 0


def test_the_ca_file_only_changes_the_trust_anchor() -> None:
    settings = _settings(993, ca_file=CERT)
    assert settings.use_ssl is True
    assert settings.ssl_ca_file == str(CERT)
    assert settings.port == 993  # 显式端口不被 CA 设置影响


def test_the_ca_file_must_exist() -> None:
    with pytest.raises(ConfigurationError):
        load_imap_settings(
            {
                "B2_IMAP_HOST": "imap.example.edu",
                "B2_IMAP_USERNAME": "inbox@example.edu",
                "B2_IMAP_PASSWORD": "secret",
                "B2_IMAP_MAILBOX": "INBOX",
                "B2_IMAP_USE_SSL": "true",
                "B2_IMAP_SSL_CA_FILE": str(CERT.parent / "missing.pem"),
            }
        )


def test_the_ca_file_is_loaded_from_the_environment() -> None:
    settings = load_imap_settings(
        {
            "B2_IMAP_HOST": "imap.example.edu",
            "B2_IMAP_USERNAME": "inbox@example.edu",
            "B2_IMAP_PASSWORD": "secret",
            "B2_IMAP_MAILBOX": "INBOX",
            "B2_IMAP_USE_SSL": "true",
            "B2_IMAP_SSL_CA_FILE": str(CERT),
        }
    )
    assert settings is not None
    assert settings.ssl_ca_file == str(CERT)
