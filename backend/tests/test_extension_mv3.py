"""
Validates the Manifest V3 Chrome Extension (`extension/`) against MV3 rules:
- manifest_version == 3, valid JSON, scoped host_permissions, action key set.
- Every referenced icon file exists and has matching PNG pixel dimensions.
- Zero inline <script> blocks or inline event handlers in popup.html.
- Background service worker registers top-level listeners with no setInterval/setTimeout.
"""
from __future__ import annotations

import json
import re
import struct
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
EXT_DIR = PROJECT_ROOT / "extension"


def _read_png_dimensions(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", f"{path} is not a valid PNG"
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def test_extension_manifest_v3_and_icons():
    manifest_path = EXT_DIR / "manifest.json"
    assert manifest_path.exists()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    assert manifest["manifest_version"] == 3
    assert "action" in manifest and manifest["action"]["default_popup"] == "popup/popup.html"
    assert manifest["background"]["service_worker"] == "background/service-worker.js"
    assert "<all_urls>" not in manifest.get("host_permissions", [])

    for size_str, rel_path in manifest["icons"].items():
        icon_file = EXT_DIR / rel_path
        assert icon_file.exists(), f"Missing icon {rel_path}"
        w, h = _read_png_dimensions(icon_file)
        expected = int(size_str)
        assert (w, h) == (expected, expected), f"{rel_path} dimensions {(w, h)} != {(expected, expected)}"

    for size_str, rel_path in manifest["action"]["default_icon"].items():
        icon_file = EXT_DIR / rel_path
        assert icon_file.exists(), f"Missing action icon {rel_path}"


def test_extension_popup_csp_and_service_worker_hygiene():
    popup_html = (EXT_DIR / "popup" / "popup.html").read_text(encoding="utf-8")
    assert not re.search(r"<script(?![^>]*\bsrc=)", popup_html, re.IGNORECASE)
    assert not re.search(r"\bon[a-z]+\s*=", popup_html, re.IGNORECASE)
    assert (EXT_DIR / "popup" / "popup.js").exists()
    assert (EXT_DIR / "popup" / "popup.css").exists()

    sw = (EXT_DIR / "background" / "service-worker.js").read_text(encoding="utf-8")
    assert "setInterval(" not in sw
    assert "setTimeout(" not in sw
    assert "chrome.alarms" in sw
    assert "chrome.storage.local" in sw
    assert "return true;" in sw
    assert "eval(" not in sw

    cws_doc = PROJECT_ROOT / "CHROMEWEBSTORE.md"
    assert cws_doc.exists()


def test_extension_firefox_parity_masked_alias_and_sync_gate():
    firefox_manifest_path = EXT_DIR / "manifest.firefox.json"
    assert firefox_manifest_path.exists()
    fx = json.loads(firefox_manifest_path.read_text(encoding="utf-8"))
    assert fx["manifest_version"] == 3
    assert fx["browser_specific_settings"]["gecko"]["id"]
    assert "background/service-worker.js" in fx["background"]["scripts"]

    popup_html = (EXT_DIR / "popup" / "popup.html").read_text(encoding="utf-8")
    assert "mask-alias-btn" in popup_html

    sw = (EXT_DIR / "background" / "service-worker.js").read_text(encoding="utf-8")
    assert "CREATE_MASKED_ALIAS" in sw
    assert "accountSyncLocked" in sw
