"""
Isolated Inbound Staging SMTP Capture Sink (Pro Developer / On-Demand).

Security & Zero-Outbound-SMTP Guarantee:
- Implements a standalone receive-only asyncio SMTP DATA capture listener
  intended for local/staging dev apps (`SMTP_HOST=127.0.0.1 SMTP_PORT=2526`).
- Captures incoming MIME bytes and delivers them directly into `_async_process`.
- Opens ZERO outbound network sockets and performs ZERO external SMTP relay.
"""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

import structlog

logger = structlog.get_logger(__name__)


async def handle_staging_smtp_session(
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
    on_deliver: Callable[[bytes, str], Awaitable[dict]],
) -> None:
    """Handle one receive-only staging SMTP session and deliver DATA payload into inbound pipeline."""
    recipients: list[str] = []
    in_data = False
    data_lines: list[bytes] = []

    async def send_line(msg: str) -> None:
        writer.write((msg + "\r\n").encode("ascii"))
        await writer.drain()

    try:
        await send_line("220 staging-capture.local ESMTP Receive-Only Sandbox Sink")
        while True:
            raw_line = await asyncio.wait_for(reader.readline(), timeout=30.0)
            if not raw_line:
                break

            if in_data:
                stripped = raw_line.rstrip(b"\r\n")
                if stripped == b".":
                    in_data = False
                    raw_email = b"\r\n".join(data_lines)
                    data_lines.clear()
                    target = recipients[0] if recipients else "staging@mail.example.com"
                    await on_deliver(raw_email, target)
                    recipients.clear()
                    await send_line("250 2.0.0 OK: Captured in isolated receive-only staging sink")
                else:
                    if stripped.startswith(b".."):
                        stripped = stripped[1:]
                    data_lines.append(stripped)
                continue

            cmd_line = raw_line.decode("utf-8", errors="replace").strip()
            upper = cmd_line.upper()

            if upper.startswith("EHLO") or upper.startswith("HELO"):
                await send_line("250-staging-capture.local")
                await send_line("250 SIZE 104857600")
            elif upper.startswith("MAIL FROM:"):
                recipients.clear()
                await send_line("250 2.1.0 OK")
            elif upper.startswith("RCPT TO:"):
                addr = cmd_line.split(":", 1)[1].strip().strip("<>").lower()
                if addr:
                    recipients.append(addr)
                await send_line("250 2.1.5 Recipient accepted into staging sink")
            elif upper == "DATA":
                in_data = True
                data_lines.clear()
                await send_line("354 Start mail input; end with <CRLF>.<CRLF>")
            elif upper == "NOOP":
                await send_line("250 2.0.0 OK")
            elif upper == "RSET":
                recipients.clear()
                await send_line("250 2.0.0 OK")
            elif upper == "QUIT":
                await send_line("221 2.0.0 Bye")
                break
            elif upper.startswith("AUTH") or upper.startswith("STARTTLS"):
                await send_line("502 5.5.1 Receive-only capture sink; TLS/relay disabled")
            else:
                await send_line("500 5.5.2 Command not supported")
    except Exception as exc:
        logger.debug("staging_sink_session_ended", error=str(exc))
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass


async def start_staging_sink(
    host: str = "127.0.0.1",
    port: int = 2526,
    on_deliver: Callable[[bytes, str], Awaitable[dict]] | None = None,
) -> asyncio.Server:
    """Start the isolated receive-only staging capture SMTP server."""
    if on_deliver is None:
        from workers.email_processor import _async_process
        on_deliver = _async_process

    server = await asyncio.start_server(
        lambda r, w: handle_staging_smtp_session(r, w, on_deliver),
        host,
        port,
    )
    logger.info("staging_smtp_sink_listening", host=host, port=port)
    return server
