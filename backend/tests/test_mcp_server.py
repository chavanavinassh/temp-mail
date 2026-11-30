"""
Unit tests for the TempMail Native MCP Server.
"""
from unittest.mock import MagicMock

from mcp_server import McpServer, TempMailClient


def test_mcp_initialize():
    mock_client = MagicMock(spec=TempMailClient)
    server = McpServer(mock_client)

    req = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "test-agent", "version": "1.0"},
        },
    }
    resp = server.handle_request(req)
    assert resp is not None
    assert resp["jsonrpc"] == "2.0"
    assert resp["id"] == 1
    assert resp["result"]["protocolVersion"] == "2024-11-05"
    assert "tools" in resp["result"]["capabilities"]
    assert resp["result"]["serverInfo"]["name"] == "tempmail-mcp-server"


def test_mcp_initialized_notification():
    mock_client = MagicMock(spec=TempMailClient)
    server = McpServer(mock_client)

    notification = {
        "jsonrpc": "2.0",
        "method": "notifications/initialized",
    }
    resp = server.handle_request(notification)
    assert resp is None


def test_mcp_ping():
    mock_client = MagicMock(spec=TempMailClient)
    server = McpServer(mock_client)

    req = {"jsonrpc": "2.0", "id": 2, "method": "ping"}
    resp = server.handle_request(req)
    assert resp == {"jsonrpc": "2.0", "id": 2, "result": {}}


def test_mcp_tools_list():
    mock_client = MagicMock(spec=TempMailClient)
    server = McpServer(mock_client)

    req = {"jsonrpc": "2.0", "id": 3, "method": "tools/list"}
    resp = server.handle_request(req)
    assert resp is not None
    tools = resp["result"]["tools"]
    tool_names = [t["name"] for t in tools]

    expected = [
        "create_inbox",
        "list_messages",
        "get_message",
        "wait_for_otp",
        "wait_for_verification_link",
        "export_eml",
        "delete_inbox",
    ]
    for exp in expected:
        assert exp in tool_names


def test_mcp_tools_call_create_inbox():
    mock_client = MagicMock(spec=TempMailClient)
    mock_client.create_inbox.return_value = {
        "id": "11111111-1111-1111-1111-111111111111",
        "address": "test-alias@mail.example.com",
        "access_token": "token-123",
        "expires_at": "2026-11-23T00:00:00Z",
    }
    server = McpServer(mock_client)

    req = {
        "jsonrpc": "2.0",
        "id": 4,
        "method": "tools/call",
        "params": {
            "name": "create_inbox",
            "arguments": {"custom_alias": "test-alias"},
        },
    }
    resp = server.handle_request(req)
    assert resp is not None
    assert resp["result"]["isError"] is False
    assert "test-alias@mail.example.com" in resp["result"]["content"][0]["text"]
    mock_client.create_inbox.assert_called_once_with(
        custom_alias="test-alias",
        custom_label=None,
        domain=None,
    )


def test_mcp_tools_call_wait_for_otp():
    mock_client = MagicMock(spec=TempMailClient)
    mock_client.wait_for_otp.return_value = {
        "otp": "839201",
        "message_id": "msg-123",
        "subject": "Your verification code",
    }
    server = McpServer(mock_client)

    req = {
        "jsonrpc": "2.0",
        "id": 5,
        "method": "tools/call",
        "params": {
            "name": "wait_for_otp",
            "arguments": {"inbox_id": "ib-1", "timeout_seconds": 30},
        },
    }
    resp = server.handle_request(req)
    assert resp is not None
    assert resp["result"]["isError"] is False
    assert "839201" in resp["result"]["content"][0]["text"]


def test_mcp_tools_call_wait_for_verification_link():
    mock_client = MagicMock(spec=TempMailClient)
    mock_client.wait_for_verification_link.return_value = {
        "verification_link": "https://example.com/activate?token=abc987",
        "message_id": "msg-456",
    }
    server = McpServer(mock_client)

    req = {
        "jsonrpc": "2.0",
        "id": 6,
        "method": "tools/call",
        "params": {
            "name": "wait_for_verification_link",
            "arguments": {"inbox_id": "ib-1"},
        },
    }
    resp = server.handle_request(req)
    assert resp is not None
    assert resp["result"]["isError"] is False
    assert "https://example.com/activate?token=abc987" in resp["result"]["content"][0]["text"]


def test_mcp_tools_call_unknown_tool():
    mock_client = MagicMock(spec=TempMailClient)
    server = McpServer(mock_client)

    req = {
        "jsonrpc": "2.0",
        "id": 7,
        "method": "tools/call",
        "params": {"name": "non_existent_tool", "arguments": {}},
    }
    resp = server.handle_request(req)
    assert resp is not None
    assert resp["result"]["isError"] is True
    assert "Unknown tool" in resp["result"]["content"][0]["text"]


def test_mcp_unknown_method():
    mock_client = MagicMock(spec=TempMailClient)
    server = McpServer(mock_client)

    req = {"jsonrpc": "2.0", "id": 8, "method": "unknown/method"}
    resp = server.handle_request(req)
    assert resp is not None
    assert resp["error"]["code"] == -32601


def test_mcp_pro_tools_list_and_calls():
    mock_client = MagicMock(spec=TempMailClient)
    mock_client.wait_for_email.return_value = {"id": "m-1", "subject": "Welcome"}
    mock_client.match_content.return_value = {"matched": True, "matches": ["token123"]}
    mock_client.extract_schema.return_value = {"extracted": {"otp": "998877"}}
    mock_client.audit_email.return_value = {"spam_score": 0.0, "broken_links": []}
    mock_client.inject_message.return_value = {"status": "injected"}
    server = McpServer(mock_client)

    list_resp = server.handle_request({"jsonrpc": "2.0", "id": 9, "method": "tools/list"})
    names = [t["name"] for t in list_resp["result"]["tools"]]
    for expected in ("wait_for_email", "match_content", "extract_schema", "audit_email", "inject_message"):
        assert expected in names

    inject_resp = server.handle_request({
        "jsonrpc": "2.0",
        "id": 10,
        "method": "tools/call",
        "params": {"name": "inject_message", "arguments": {"inbox_id": "ib-1", "subject": "Hello", "body_text": "OTP 998877"}},
    })
    assert inject_resp["result"]["isError"] is False
    assert "injected" in inject_resp["result"]["content"][0]["text"]
