"""
Tracking Pixel Stripper.

Detects and neutralizes hidden tracking pixels (web beacons) in HTML email bodies.
Prevents email senders from tracking:
- When a recipient opens an email (read receipts)
- Recipient IP address, approximate geolocation, and device user-agent
- Reading frequency and duration

Security / Privacy:
- Never executes or downloads remote resources.
- Replaces tracking tags with harmless HTML comments.
- Preserves standard readable email markup and non-tracking images.
"""
from __future__ import annotations

import re

# Regex to match <img> tags
_IMG_TAG_RE = re.compile(r"<img\b([^>]*)>", re.IGNORECASE)

# Attributes indicating 0x0 or 1x1 dimensions
_ZERO_OR_ONE_DIM_RE = re.compile(
    r"""(?:\bwidth\s*=\s*["']?\s*(?:0|1)(?:px)?\s*["']?|\bheight\s*=\s*["']?\s*(?:0|1)(?:px)?\s*["']?)""",
    re.IGNORECASE,
)

# Inline CSS styles indicating hidden or zero/one pixel images
_HIDDEN_STYLE_RE = re.compile(
    r"""style\s*=\s*["'][^"']*(?:display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0(?:\.0+)?|width\s*:\s*(?:0|1)px|height\s*:\s*(?:0|1)px)[^"']*["']""",
    re.IGNORECASE,
)

# Known tracking beacon URL patterns
_TRACKING_URL_PATTERNS = [
    r"https?://[^\s\"']*(?:/open|/track|/beacon|/pixel|/wf/open|/t/open|/o/|/trk|wf-pixel)[^\s\"']*",
    r"https?://[^\s\"']*(?:sendgrid\.net|mandrillapp\.com|mailgun\.net|hubspot\.com|list-manage\.com|constantcontact\.com|cmail\d+\.com)[^\s\"']*(?:open|track|pixel)[^\s\"']*",
    r"data:image/(?:gif|png);base64,R0lGODlhAQAB[^\s\"']*",  # Standard transparent 1x1 GIF
]
_TRACKING_URL_RE = re.compile("|".join(_TRACKING_URL_PATTERNS), re.IGNORECASE)

# Placeholder replacement comment
REPLACEMENT_COMMENT = "<!-- [TempMail] Tracking Pixel Neutralized -->"


def is_tracking_pixel(tag_attrs: str) -> bool:
    """
    Evaluates whether the attributes of an <img> tag match a tracking pixel / web beacon.
    Checks:
    1. Zero or 1-pixel width/height attributes (e.g. width="1" height="1")
    2. Hidden or zero-dimension inline CSS (e.g. style="display:none", style="width:1px")
    3. Known tracking endpoint patterns or transparent 1x1 data URIs in src
    """
    # 1. Dimension check
    if _ZERO_OR_ONE_DIM_RE.search(tag_attrs):
        return True

    # 2. Hidden CSS check
    if _HIDDEN_STYLE_RE.search(tag_attrs):
        return True

    # 3. Known tracking URL in src
    src_match = re.search(r"""src\s*=\s*["']([^"']+)["']""", tag_attrs, re.IGNORECASE)
    if src_match:
        src_url = src_match.group(1).strip()
        if _TRACKING_URL_RE.search(src_url):
            return True

    return False


def strip_tracking_pixels(html: str) -> tuple[str, int]:
    """
    Inspects HTML content, strips all detected tracking pixels, and counts how many were removed.

    Args:
        html: Raw or sanitized HTML string.

    Returns:
        tuple[str, int]: (neutralized_html, count_of_pixels_stripped)
    """
    if not html:
        return html, 0

    stripped_count = 0

    def _replace_img(match: re.Match[str]) -> str:
        nonlocal stripped_count
        attrs = match.group(1)
        if is_tracking_pixel(attrs):
            stripped_count += 1
            return REPLACEMENT_COMMENT
        return match.group(0)

    neutralized_html = _IMG_TAG_RE.sub(_replace_img, html)
    return neutralized_html, stripped_count
