"""
ClamAV Antivirus Scanner module.

Communicates with the clamd daemon using the zINSTREAM protocol over TCP.
"""
from __future__ import annotations

import asyncio
import socket
import struct

import structlog

from config import get_settings

logger = structlog.get_logger(__name__)

CHUNK_SIZE = 64 * 1024  # 64 KB


def parse_clamd_response(response: str) -> tuple[bool, str]:
    """
    Parse a response string from clamd.

    Examples:
        "stream: OK" -> (False, "")
        "stream: Win.Test.EICAR_HDB-1 FOUND" -> (True, "Win.Test.EICAR_HDB-1")
        "stream: Size limit exceeded ERROR" -> (False, "")
    """
    cleaned = response.strip()
    if not cleaned:
        return False, ""

    if cleaned.endswith("OK"):
        return False, ""

    if "FOUND" in cleaned:
        parts = cleaned.split()
        if len(parts) >= 3 and parts[-1] == "FOUND":
            virus_name = " ".join(parts[1:-1])
            return True, virus_name
        return True, "Malware"

    if "ERROR" in cleaned:
        logger.warning("clamav_error_response", response=cleaned)
        return False, ""

    return False, ""


def scan_bytes(
    data: bytes,
    host: str | None = None,
    port: int | None = None,
    timeout: float = 10.0,
) -> tuple[bool, str]:
    """
    Synchronously scan raw bytes for malware using ClamAV clamd INSTREAM protocol.

    Returns:
        (is_infected, virus_name)
    """
    settings = get_settings()
    if not settings.clamav_enabled and host is None:
        return False, ""

    clam_host = host or settings.clamav_host
    clam_port = port or settings.clamav_port

    try:
        with socket.create_connection((clam_host, clam_port), timeout=timeout) as sock:
            sock.sendall(b"zINSTREAM\0")

            offset = 0
            total_len = len(data)
            while offset < total_len:
                chunk = data[offset : offset + CHUNK_SIZE]
                chunk_len = len(chunk)
                sock.sendall(struct.pack(">I", chunk_len) + chunk)
                offset += chunk_len

            sock.sendall(struct.pack(">I", 0))

            response_chunks = []
            while True:
                buf = sock.recv(1024)
                if not buf:
                    break
                response_chunks.append(buf)
                if b"\n" in buf:
                    break

            raw_resp = b"".join(response_chunks).decode("utf-8", errors="replace")
            return parse_clamd_response(raw_resp)

    except (TimeoutError, ConnectionError, OSError) as exc:
        logger.warning("clamav_scan_connection_error", error=str(exc), host=clam_host, port=clam_port)
        return False, ""
    except Exception as exc:
        logger.error("clamav_scan_unexpected_error", error=str(exc))
        return False, ""


async def async_scan_bytes(
    data: bytes,
    host: str | None = None,
    port: int | None = None,
    timeout: float = 10.0,
) -> tuple[bool, str]:
    """
    Asynchronously scan raw bytes for malware using ClamAV clamd INSTREAM protocol.

    Returns:
        (is_infected, virus_name)
    """
    settings = get_settings()
    if not settings.clamav_enabled and host is None:
        return False, ""

    clam_host = host or settings.clamav_host
    clam_port = port or settings.clamav_port

    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(clam_host, clam_port),
            timeout=timeout,
        )

        writer.write(b"zINSTREAM\0")
        await writer.drain()

        offset = 0
        total_len = len(data)
        while offset < total_len:
            chunk = data[offset : offset + CHUNK_SIZE]
            chunk_len = len(chunk)
            writer.write(struct.pack(">I", chunk_len) + chunk)
            await writer.drain()
            offset += chunk_len

        writer.write(struct.pack(">I", 0))
        await writer.drain()

        raw_line = await asyncio.wait_for(reader.readline(), timeout=timeout)
        writer.close()
        await writer.wait_closed()

        return parse_clamd_response(raw_line.decode("utf-8", errors="replace"))

    except (TimeoutError, ConnectionError, OSError) as exc:
        logger.warning("clamav_async_scan_connection_error", error=str(exc), host=clam_host, port=clam_port)
        return False, ""
    except Exception as exc:
        logger.error("clamav_async_scan_unexpected_error", error=str(exc))
        return False, ""
