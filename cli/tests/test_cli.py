"""
Unit tests for the TempMail CLI tool.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).parent.parent))

from tempmail import (
    build_parser,
    cmd_create,
    cmd_delete,
    cmd_messages,
    cmd_read,
    cmd_status,
    cmd_wait_otp,
    load_session,
    save_session,
)


def test_build_parser():
    parser = build_parser()
    assert parser is not None
    args = parser.parse_args(["create", "--alias", "tester"])
    assert args.command == "create"
    assert args.alias == "tester"

    args_otp = parser.parse_args(["wait-otp", "--timeout", "30"])
    assert args_otp.command == "wait-otp"
    assert args_otp.timeout == 30


def test_session_lifecycle(tmp_path, monkeypatch):
    test_session_file = tmp_path / "session.json"
    monkeypatch.setattr("tempmail.SESSION_FILE", test_session_file)
    monkeypatch.setattr("tempmail.CONFIG_DIR", tmp_path)

    assert load_session() is None
    data = {"id": "ib-1", "address": "test@domain.com", "access_token": "tok"}
    save_session(data)

    loaded = load_session()
    assert loaded == data


def test_cmd_create(tmp_path, monkeypatch, capsys):
    test_session_file = tmp_path / "session.json"
    monkeypatch.setattr("tempmail.SESSION_FILE", test_session_file)
    monkeypatch.setattr("tempmail.CONFIG_DIR", tmp_path)

    mock_api = MagicMock()
    mock_api.api_key = None
    mock_api.base_url = "http://test"
    mock_api._request.return_value = {
        "id": "12345",
        "address": "cli-test@mail.example.com",
        "access_token": "token123",
        "expires_at": "2026-11-23T00:00:00Z",
    }

    args = argparse.Namespace(alias="cli-test", label="test", domain=None)
    cmd_create(args, mock_api)

    captured = capsys.readouterr()
    assert "cli-test@mail.example.com" in captured.out
    saved = load_session()
    assert saved["address"] == "cli-test@mail.example.com"


def test_cmd_status(tmp_path, monkeypatch, capsys):
    test_session_file = tmp_path / "session.json"
    monkeypatch.setattr("tempmail.SESSION_FILE", test_session_file)
    monkeypatch.setattr("tempmail.CONFIG_DIR", tmp_path)

    save_session({
        "id": "12345",
        "address": "status-test@mail.example.com",
        "expires_at": "2026-11-23T00:00:00Z",
        "api_url": "http://test",
    })

    args = argparse.Namespace()
    cmd_status(args, MagicMock())
    captured = capsys.readouterr()
    assert "status-test@mail.example.com" in captured.out


def test_cmd_messages(tmp_path, monkeypatch, capsys):
    test_session_file = tmp_path / "session.json"
    monkeypatch.setattr("tempmail.SESSION_FILE", test_session_file)
    monkeypatch.setattr("tempmail.CONFIG_DIR", tmp_path)

    save_session({"id": "ib-test", "address": "test@domain.com"})

    mock_api = MagicMock()
    mock_api._request.return_value = [
        {
            "id": "msg-1",
            "from_address": "sender@external.com",
            "subject": "Your Login OTP",
            "received_at": "2026-11-22T00:00:00Z",
            "otp_detected": True,
            "verification_link_detected": False,
            "tracking_pixels_stripped": 2,
            "is_spam": False,
        }
    ]

    args = argparse.Namespace(inbox_id=None, search=None, otp_only=False)
    cmd_messages(args, mock_api)
    captured = capsys.readouterr()
    assert "Your Login OTP" in captured.out
    assert "[OTP]" in captured.out
    assert "[2 Pixels Blocked]" in captured.out


def test_cmd_read(capsys):
    mock_api = MagicMock()
    mock_api._request.return_value = {
        "id": "msg-1",
        "from_address": "sender@external.com",
        "to_address": "test@domain.com",
        "subject": "Important Account Verification",
        "received_at": "2026-11-22T00:00:00Z",
        "tracking_pixels_stripped": 1,
        "body_text": "Please use code 482910 to confirm your email.",
    }

    args = argparse.Namespace(message_id="msg-1")
    cmd_read(args, mock_api)
    captured = capsys.readouterr()
    assert "Important Account Verification" in captured.out
    assert "482910" in captured.out
    assert "🛡️ 1 tracking pixel(s) blocked" in captured.out


def test_cmd_wait_otp(tmp_path, monkeypatch, capsys):
    test_session_file = tmp_path / "session.json"
    monkeypatch.setattr("tempmail.SESSION_FILE", test_session_file)
    monkeypatch.setattr("tempmail.CONFIG_DIR", tmp_path)

    save_session({"id": "ib-test"})

    mock_api = MagicMock()
    mock_api._request.side_effect = [
        [{"id": "msg-1"}],
        {
            "id": "msg-1",
            "subject": "Verification",
            "body_text": "Your OTP is 736192. Do not share it.",
        },
    ]

    args = argparse.Namespace(inbox_id=None, timeout=5)
    cmd_wait_otp(args, mock_api)
    captured = capsys.readouterr()
    assert "736192" in captured.out


def test_cmd_delete(tmp_path, monkeypatch, capsys):
    test_session_file = tmp_path / "session.json"
    monkeypatch.setattr("tempmail.SESSION_FILE", test_session_file)
    monkeypatch.setattr("tempmail.CONFIG_DIR", tmp_path)

    save_session({"id": "ib-to-delete"})

    mock_api = MagicMock()
    mock_api.api_key = None
    args = argparse.Namespace(inbox_id=None)

    cmd_delete(args, mock_api)
    captured = capsys.readouterr()
    assert "disposed" in captured.out
    assert load_session() is None


def test_cmd_wait_email_and_inject(tmp_path, monkeypatch, capsys):
    from tempmail import cmd_inject, cmd_qa_audit, cmd_wait_email

    test_session_file = tmp_path / "session.json"
    monkeypatch.setattr("tempmail.SESSION_FILE", test_session_file)
    monkeypatch.setattr("tempmail.CONFIG_DIR", tmp_path)
    save_session({"id": "ib-pro"})

    mock_api = MagicMock()
    mock_api._request.side_effect = [
        {"status": "injected", "inbox_id": "ib-pro"},
        {"id": "msg-pro", "subject": "CI Test"},
        {"spam_score": 0.1},
    ]

    cmd_inject(
        argparse.Namespace(inbox_id=None, sender="ci@app.dev", subject="CI Test", body="OTP 123456"),
        mock_api,
    )
    assert "injected" in capsys.readouterr().out

    cmd_wait_email(
        argparse.Namespace(inbox_id=None, timeout=10, subject="CI", tag_prefix=None, otp_only=False),
        mock_api,
    )
    assert "msg-pro" in capsys.readouterr().out

    cmd_qa_audit(argparse.Namespace(message_id="msg-pro"), mock_api)
    assert "spam_score" in capsys.readouterr().out
