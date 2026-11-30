"""
Email Intelligence and Smart Security Engine.
Provides:
1. Smart OTP Extraction & Brand Recognition (Google, Amazon, GitHub, etc.)
2. Automatic Email Classification (OTP, Promotional, Social, Transactional)
3. Sender Authentication Signals (SPF, DKIM verification parsing)
4. Phishing Heuristics & Suspicious Link Detection
5. Extractive Email Summarizer for rapid takeaways
"""
from __future__ import annotations

import html as html_lib
import re
from typing import Any
from urllib.parse import parse_qs, urlparse

# Major brand signatures for OTP service recognition
KNOWN_SERVICES: list[tuple[str, re.Pattern[str]]] = [
    ("Google", re.compile(r"google(\.com)?|gmail|google verification", re.I)),
    ("Amazon", re.compile(r"amazon(\.com|\.in|\.co\.uk)?|aws", re.I)),
    ("Microsoft", re.compile(r"microsoft(\.com)?|live\.com|outlook|azure", re.I)),
    ("GitHub", re.compile(r"github(\.com)?", re.I)),
    ("Meta / Facebook", re.compile(r"facebook(\.com)?|meta(\.com)?|instagram", re.I)),
    ("Apple", re.compile(r"apple(\.com)?|apple id|icloud", re.I)),
    ("WhatsApp", re.compile(r"whatsapp(\.com)?", re.I)),
    ("Twitter / X", re.compile(r"twitter(\.com)?|x\.com", re.I)),
    ("Discord", re.compile(r"discord(\.com|\.gg)?", re.I)),
    ("Netflix", re.compile(r"netflix(\.com)?", re.I)),
    ("PayPal", re.compile(r"paypal(\.com)?", re.I)),
    ("Uber", re.compile(r"uber(\.com)?", re.I)),
    ("Stripe", re.compile(r"stripe(\.com)?", re.I)),
    ("Spotify", re.compile(r"spotify(\.com)?", re.I)),
    ("LinkedIn", re.compile(r"linkedin(\.com)?", re.I)),
    ("Steam", re.compile(r"steampowered(\.com)?|steam", re.I)),
    ("Telegram", re.compile(r"telegram(\.org|\.me)?", re.I)),
    ("Reddit", re.compile(r"reddit(\.com)?", re.I)),
    ("Airbnb", re.compile(r"airbnb(\.com)?", re.I)),
]

# Patterns for specific vendor prefixes (e.g. G-123456)
GOOGLE_CODE_RE = re.compile(r"\b(G-\d{6})\b")
# Contextual OTP extraction: code following common keywords
CONTEXTUAL_OTP_RE = re.compile(
    r"(?:code|otp|verification|pin|password|token|passcode)(?:\s+is|\s*:|\s*[-=]|\s+to)?\s*[:\s]*\b([0-9]{4,8})\b",
    re.I,
)
# Standalone 4-8 digit numeric code
GENERIC_OTP_RE = re.compile(r"\b(\d{4,8})\b")

# Expiration instructions pattern
EXPIRY_RE = re.compile(
    r"(?:valid|expires?|expire|within)\s+(?:for\s+|in\s+)?([0-9]+\s+(?:minutes|minute|mins|min|hours|hour|seconds|sec))",
    re.I,
)

# Promotional keywords
PROMO_KEYWORDS_RE = re.compile(
    r"\b(?:unsubscribe|newsletter|discount|deal|% off|promo|promotional|sale|shop now|special offer)\b",
    re.I,
)

# Social keywords / domains
SOCIAL_DOMAINS_RE = re.compile(
    r"\b(?:linkedin|twitter|instagram|facebook|discord|reddit|tiktok|pinterest)\b",
    re.I,
)


def extract_otp_details(
    text: str,
    from_str: str = "",
    subject: str = "",
) -> tuple[bool, str | None, str | None, str | None]:
    """
    Extracts OTP code, recognizes brand/service, and extracts expiration hint.
    Returns: (otp_detected, otp_code, otp_service, otp_expiry_hint)
    """
    combined = f"{subject} {text}"
    otp_detected = False
    otp_code: str | None = None
    otp_service: str | None = None
    otp_expiry: str | None = None

    # 1. Detect service name
    for service_name, pattern in KNOWN_SERVICES:
        if pattern.search(from_str) or pattern.search(subject):
            otp_service = service_name
            break

    if not otp_service and from_str:
        # Fallback to domain name from sender
        match = re.search(r"@([a-zA-Z0-9.-]+)", from_str)
        if match:
            domain_part = match.group(1).split(".")[0]
            if domain_part and domain_part.lower() not in ("mail", "smtp", "info", "support"):
                otp_service = domain_part.capitalize()

    # 2. Extract code
    # Check vendor prefix first (Google G-xxxxxx)
    g_match = GOOGLE_CODE_RE.search(combined)
    if g_match:
        otp_detected = True
        otp_code = g_match.group(1)
        if not otp_service:
            otp_service = "Google"
    else:
        # Contextual search
        c_match = CONTEXTUAL_OTP_RE.search(combined)
        if c_match:
            otp_detected = True
            otp_code = c_match.group(1)
        else:
            # Fallback generic numeric
            gen_match = GENERIC_OTP_RE.search(combined)
            if gen_match and ("code" in combined.lower() or "verify" in combined.lower() or "otp" in combined.lower()):
                otp_detected = True
                otp_code = gen_match.group(1)

    # 3. Extract expiry hint
    exp_match = EXPIRY_RE.search(combined)
    if exp_match:
        otp_expiry = exp_match.group(1).strip()

    return otp_detected, otp_code, otp_service, otp_expiry


def classify_email_category(
    subject: str,
    from_str: str,
    text: str,
    is_otp: bool,
) -> str:
    """Classifies email into 'otp', 'promotional', 'social', or 'transactional'."""
    if is_otp:
        return "otp"

    combined = f"{subject} {from_str} {text}"
    if PROMO_KEYWORDS_RE.search(combined):
        return "promotional"

    if SOCIAL_DOMAINS_RE.search(combined):
        return "social"

    return "transactional"


def extract_auth_signals(headers: dict[str, Any]) -> tuple[str, str]:
    """
    Extracts SPF and DKIM status from headers.
    Returns (spf_status, dkim_status).
    """
    spf_status = "none"
    dkim_status = "none"

    received_spf = str(headers.get("Received-SPF", "")).lower()
    auth_results = str(headers.get("Authentication-Results", "")).lower()

    # SPF determination
    if "pass" in received_spf or "spf=pass" in auth_results:
        spf_status = "pass"
    elif "fail" in received_spf or "spf=fail" in auth_results:
        spf_status = "fail"
    elif "softfail" in received_spf or "spf=softfail" in auth_results:
        spf_status = "softfail"

    # DKIM determination
    if "dkim=pass" in auth_results or "DKIM-Signature" in headers:
        dkim_status = "pass"
    elif "dkim=fail" in auth_results:
        dkim_status = "fail"

    return spf_status, dkim_status


def extract_advanced_auth_signals(
    headers: dict[str, Any],
    from_str: str = "",
) -> tuple[str, str, str, dict[str, Any]]:
    """
    Advanced SPF / DKIM / DMARC verification signals for Premium & Business tiers.
    Extracts: (spf_status, dkim_status, dmarc_status, auth_signatures_detail)
    """
    spf_status, dkim_status = extract_auth_signals(headers)
    auth_results = str(headers.get("Authentication-Results", "")).lower()

    # DMARC determination
    dmarc_status = "none"
    if "dmarc=pass" in auth_results:
        dmarc_status = "pass"
    elif "dmarc=fail" in auth_results:
        dmarc_status = "fail"
    elif spf_status == "pass" and dkim_status == "pass":
        dmarc_status = "pass"

    # Detail dictionary
    detail: dict[str, Any] = {
        "spf_status": spf_status,
        "dkim_status": dkim_status,
        "dmarc_status": dmarc_status,
        "dmarc_alignment": "aligned" if dmarc_status == "pass" else "unaligned",
    }

    # DKIM raw signature inspection
    dkim_sig = headers.get("DKIM-Signature") or headers.get("dkim-signature")
    if dkim_sig:
        dkim_str = str(dkim_sig)
        detail["raw_dkim_present"] = True
        detail["raw_signature_snippet"] = dkim_str[:120] + ("..." if len(dkim_str) > 120 else "")

        # Extract d= domain
        d_match = re.search(r"\bd=([a-zA-Z0-9.-]+)", dkim_str)
        if d_match:
            detail["dkim_domain"] = d_match.group(1)

        # Extract s= selector
        s_match = re.search(r"\bs=([a-zA-Z0-9_-]+)", dkim_str)
        if s_match:
            detail["dkim_selector"] = s_match.group(1)

        # Extract a= algorithm
        a_match = re.search(r"\ba=([a-zA-Z0-9_-]+)", dkim_str)
        if a_match:
            detail["dkim_algorithm"] = a_match.group(1)
    else:
        detail["raw_dkim_present"] = False

    # MTA reverse DNS from Received header
    received = str(headers.get("Received", ""))
    if received:
        mta_match = re.search(r"from\s+([a-zA-Z0-9.-]+)\s+\(\[?([0-9a-fA-F:.]+)?\]?\)", received)
        if mta_match:
            detail["mta_host"] = mta_match.group(1)
            detail["mta_ip"] = mta_match.group(2)
        else:
            detail["mta_host"] = "inbound-mta.relay.internal"

    return spf_status, dkim_status, dmarc_status, detail


def detect_phishing_links(html: str) -> bool:
    """
    Detects phishing link heuristics:
    1. Display text shows a domain (e.g. paypal.com) while href points to a different domain.
    2. Href points directly to an IPv4/IPv6 address.
    """
    if not html:
        return False

    # Find anchor tags: <a ...href="..." ...>text</a>
    anchor_pattern = re.compile(r'<a\s+[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', re.I | re.S)
    for match in anchor_pattern.finditer(html):
        href = match.group(1).strip()
        display_text = re.sub(r"<[^>]+>", "", match.group(2)).strip()

        parsed_href = urlparse(href)
        href_netloc = parsed_href.netloc.lower()

        # Check for direct IP address in netloc
        if re.match(r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}(?::\d+)?$", href_netloc):
            return True

        # Check if display text mimics a domain URL but points elsewhere
        display_url_match = re.search(r"\b([a-zA-Z0-9-]+\.[a-zA-Z]{2,})\b", display_text)
        if display_url_match and href_netloc:
            claimed_domain = display_url_match.group(1).lower()
            if claimed_domain not in href_netloc and not href_netloc.endswith(f".{claimed_domain}"):
                return True

    return False


def generate_email_summary(body_text: str, subject: str = "") -> str:
    """
    Generates a concise 2-4 bullet executive summary of an email.
    Uses extractive sentence scoring and key takeaway extraction.
    """
    if not body_text:
        return f"• Subject: {subject or 'No subject'}"

    # Clean lines and split sentences
    cleaned = re.sub(r"\s+", " ", body_text).strip()
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", cleaned) if len(s.strip()) > 15]

    if not sentences:
        return f"• {cleaned[:150]}"

    bullets: list[str] = []

    # Priority 1: Check for OTP or action request
    for s in sentences:
        if re.search(r"\b(?:verification|code|otp|password|confirm|click here|action required)\b", s, re.I):
            bullets.append(f"• Action: {s}")
            break

    # Priority 2: Key information or dates
    for s in sentences:
        if s not in [b.replace("• Action: ", "") for b in bullets]:
            if re.search(r"\b(?:expires|valid until|scheduled|order|payment|invoice|account)\b", s, re.I):
                bullets.append(f"• Key Detail: {s}")
                break

    # Priority 3: Add first informative sentence if under 3 bullets
    for s in sentences[:3]:
        if not any(s in b for b in bullets):
            bullets.append(f"• {s}")
            if len(bullets) >= 3:
                break

    if not bullets:
        bullets = [f"• {sentences[0]}"]

    return "\n".join(bullets[:3])


def _extract_dom_links(html_content: str, plain_text: str = "") -> list[dict[str, str]]:
    """Extract links from HTML anchors and plain-text URLs safely."""
    links: list[dict[str, str]] = []
    seen: set[str] = set()
    anchor_pattern = re.compile(r'<a\s+[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', re.I | re.S)
    for match in anchor_pattern.finditer(html_content or ""):
        href = html_lib.unescape(match.group(1).strip())
        display = re.sub(r"<[^>]+>", "", match.group(2)).strip()
        if href and href not in seen:
            seen.add(href)
            links.append({"href": href, "text": display})

    url_pattern = re.compile(r"https?://[^\s\"'<>]+", re.I)
    for match in url_pattern.finditer(plain_text or ""):
        raw_url = html_lib.unescape(match.group(0).rstrip(".,);"))
        if raw_url not in seen:
            seen.add(raw_url)
            links.append({"href": raw_url, "text": raw_url})
    return links


def extract_verification_links(html_content: str = "", plain_text: str = "") -> list[str]:
    """Return likely verification / magic / confirm URLs without server-side HTTP fetching."""
    verify_kw = re.compile(r"(?:verify|confirm|activate|token|magic|signin|login|auth|code)", re.I)
    results: list[str] = []
    for link in _extract_dom_links(html_content, plain_text):
        href = link["href"]
        text = link["text"]
        if href.startswith(("http://", "https://")) and (verify_kw.search(href) or verify_kw.search(text)):
            results.append(href)
    return results


def analyze_inbound_links_and_trust(
    *,
    html_content: str = "",
    plain_text: str = "",
    spf_status: str = "none",
    dkim_status: str = "none",
    dmarc_status: str = "none",
    is_suspicious_phishing: bool = False,
) -> dict[str, Any]:
    """
    Passive link-safety & sender auth trust pill computation (Free+ tiers).
    Flags punycode (xn--), raw IP hosts, open redirects, and display-text mismatches.
    Zero outbound network requests are ever made.
    """
    links = _extract_dom_links(html_content, plain_text)
    warnings: list[dict[str, str]] = []
    redirect_params = {"url", "redirect", "redirect_uri", "next", "target", "dest", "u", "goto"}

    for link in links:
        href = link["href"]
        display = link["text"]
        parsed = urlparse(href)
        netloc = parsed.netloc.lower()
        host = netloc.split(":")[0]

        if "xn--" in host:
            warnings.append({"type": "punycode_domain", "url": href, "detail": f"Internationalized punycode host: {host}"})
        if re.match(r"^\d{1,3}(?:\.\d{1,3}){3}$", host) or (host.startswith("[") and ":" in host):
            warnings.append({"type": "raw_ip_url", "url": href, "detail": f"Direct IP address link: {host}"})

        qs = parse_qs(parsed.query or "")
        for param_key in qs:
            if param_key.lower() in redirect_params:
                val = qs[param_key][0] if qs[param_key] else ""
                if val.startswith(("http://", "https://")) and urlparse(val).netloc.lower() != netloc:
                    warnings.append({
                        "type": "open_redirect",
                        "url": href,
                        "detail": f"Nested redirect parameter '{param_key}' points to external host",
                    })
                    break

        display_dom = re.search(r"\b([a-zA-Z0-9-]+\.[a-zA-Z]{2,})\b", display)
        if display_dom and netloc:
            claimed = display_dom.group(1).lower()
            if claimed not in netloc and not netloc.endswith(f".{claimed}"):
                warnings.append({
                    "type": "domain_mismatch",
                    "url": href,
                    "detail": f"Anchor text claims '{claimed}' but links to '{netloc}'",
                })

    flagged = is_suspicious_phishing or len(warnings) > 0
    if flagged or spf_status == "fail" or dkim_status == "fail" or dmarc_status == "fail":
        trust_pill = "caution"
        trust_label = "Caution"
    elif spf_status == "pass" and dkim_status == "pass":
        trust_pill = "verified"
        trust_label = "Verified Sender"
    elif spf_status == "pass" or dkim_status == "pass":
        trust_pill = "partial"
        trust_label = "Partially Verified"
    else:
        trust_pill = "unverified"
        trust_label = "Unverified"

    return {
        "auth_trust_pill": trust_pill,
        "auth_trust_label": trust_label,
        "link_count": len(links),
        "link_warnings": warnings[:10],
        "verification_links": extract_verification_links(html_content, plain_text)[:10],
    }


def extract_household_cards(
    *,
    subject: str = "",
    from_str: str = "",
    body_text: str = "",
    html_content: str = "",
) -> dict[str, Any]:
    """
    Extract structured consumer household cards (receipts, parcel tracking, free trials)
    on inbound arrival for Plus Family+ tiers. Deterministic with zero outbound calls.
    """
    combined = f"{subject}\n{body_text}\n{re.sub(r'<[^>]+>', ' ', html_content or '')}"
    cards: dict[str, Any] = {}

    # Merchant detection from KNOWN_SERVICES or sender domain
    merchant = None
    for svc, pat in KNOWN_SERVICES:
        if pat.search(from_str) or pat.search(subject):
            merchant = svc
            break
    if not merchant and "@" in from_str:
        m = re.search(r"@([a-zA-Z0-9.-]+)", from_str)
        if m:
            merchant = m.group(1).split(".")[0].capitalize()

    # Receipt / Order total detection
    amt_match = re.search(
        r"(?:total|amount|charged|paid|price|order(?:\s+total)?)\s*[:\-]?\s*([₹$€£]|USD|INR|EUR|GBP)\s*([0-9][0-9,]*(?:\.\d{1,2})?)",
        combined,
        re.I,
    ) or re.search(r"([₹$€£])\s*([0-9][0-9,]*(?:\.\d{1,2})?)", combined)
    if amt_match and re.search(r"\b(?:receipt|invoice|order|payment|charged|subtotal|paid)\b", combined, re.I):
        cards["receipt"] = {
            "merchant": merchant or "Merchant",
            "currency": amt_match.group(1),
            "amount": amt_match.group(2),
            "order_id": (
                m_ord.group(1)
                if (m_ord := re.search(r"(?:order|invoice)\s*#?\s*([A-Z0-9-]{4,24})", combined, re.I))
                else None
            ),
        }

    # Package / shipment tracking extraction
    track_link = next(
        (
            l["href"]
            for l in _extract_dom_links(html_content, body_text)
            if re.search(r"track|ups|fedex|usps|dhl|delhivery|bluedart|shipment|parcel", l["href"] + " " + l["text"], re.I)
        ),
        None,
    )
    track_num = re.search(r"(?:tracking(?:\s+number|#|:)?)\s*([A-Z0-9]{8,26})", combined, re.I)
    if track_link or (track_num and re.search(r"\b(?:shipped|delivery|parcel|package|courier|carrier)\b", combined, re.I)):
        cards["package"] = {
            "merchant": merchant or "Delivery",
            "tracking_number": track_num.group(1) if track_num else None,
            "tracking_url": track_link,
        }

    # Subscription free trial reminder detection
    trial_match = re.search(
        r"(?:free\s+trial|trial\s+(?:ends?|expires?|expiring)|renews?\s+automatically)\s*(?:in\s+|on\s+)?([0-9]+\s*(?:days?|hours?)|[A-Za-z]{3,9}\s+\d{1,2}(?:,\s*\d{4})?)?",
        combined,
        re.I,
    )
    if trial_match:
        cards["subscription_trial"] = {
            "service": merchant or "Subscription",
            "trial_window": (trial_match.group(1) or "Soon").strip(),
            "reminder": f"Cancel before trial ends ({(trial_match.group(1) or 'check billing date').strip()})",
        }

    return cards


def match_body_regex(
    *,
    pattern: str,
    subject: str = "",
    body_text: str = "",
    body_html: str = "",
    target: str = "all",
    flags_ignorecase: bool = True,
) -> dict[str, Any]:
    """
    Pro Developer server-side regex body matcher (decoding HTML entities like &#x3D;).
    """
    decoded_html = html_lib.unescape(body_html or "")
    decoded_text = html_lib.unescape(body_text or "")
    decoded_subj = html_lib.unescape(subject or "")

    if target == "subject":
        haystack = decoded_subj
    elif target == "text":
        haystack = decoded_text
    elif target == "html":
        haystack = decoded_html
    else:
        haystack = "\n".join(p for p in [decoded_subj, decoded_text, decoded_html] if p)

    flags = re.IGNORECASE if flags_ignorecase else 0
    compiled = re.compile(pattern, flags)
    matches = []
    for m in compiled.finditer(haystack):
        matches.append({
            "match": m.group(0),
            "groups": list(m.groups()),
            "start": m.start(),
            "end": m.end(),
        })
        if len(matches) >= 50:
            break

    return {
        "matched": len(matches) > 0,
        "count": len(matches),
        "matches": matches,
        "links": _extract_dom_links(decoded_html, decoded_text)[:25],
    }


def apply_json_schema_extractor(
    *,
    fields_spec: dict[str, Any],
    subject: str = "",
    body_text: str = "",
    body_html: str = "",
) -> dict[str, Any]:
    """Extract structured JSON key/value fields using a reusable extraction schema spec."""
    combined = "\n".join(
        html_lib.unescape(p or "")
        for p in [subject, body_text, re.sub(r"<[^>]+>", " ", body_html or "")]
        if p
    )
    extracted: dict[str, Any] = {}
    for field_name, spec in (fields_spec or {}).items():
        if isinstance(spec, str):
            pat_str, group_idx, default_val = spec, 1, None
        elif isinstance(spec, dict):
            pat_str = str(spec.get("pattern", ""))
            group_idx = int(spec.get("group", 1))
            default_val = spec.get("default")
        else:
            continue

        if not pat_str:
            extracted[field_name] = default_val
            continue
        try:
            m = re.search(pat_str, combined, re.I)
            if m:
                extracted[field_name] = m.group(group_idx) if group_idx <= len(m.groups()) else m.group(0)
            else:
                extracted[field_name] = default_val
        except re.error:
            extracted[field_name] = default_val
    return extracted


def run_qa_audit(
    *,
    subject: str = "",
    body_text: str = "",
    body_html: str = "",
    raw_headers: dict[str, Any] | None = None,
    spam_score: float | None = None,
    spf_status: str = "none",
    dkim_status: str = "none",
    dmarc_status: str = "none",
) -> dict[str, Any]:
    """
    Pro Developer Inbound QA Audit Suite (HTML/CSS client compatibility, ADA/EAA checks,
    unreplaced template tokens, hidden headers, spam score, and safe verification-link extractor).
    Zero outbound HTTP fetches are ever made.
    """
    html_src = body_html or ""
    text_src = body_text or ""
    combined = f"{subject}\n{text_src}\n{html_src}"

    # 1. HTML/CSS Email Client Compatibility
    css_issues: list[str] = []
    if "<script" in html_src.lower():
        css_issues.append("Contains <script> tag (stripped by email clients and webmail sanitizers)")
    if re.search(r"display\s*:\s*(?:flex|grid)", html_src, re.I):
        css_issues.append("Uses CSS Flexbox/Grid which breaks in older Outlook desktop versions")
    if re.search(r"position\s*:\s*(?:fixed|sticky)", html_src, re.I):
        css_issues.append("Uses CSS position:fixed/sticky (unsupported in Gmail/Outlook)")
    if re.search(r"var\(--[a-z0-9_-]+\)", html_src, re.I):
        css_issues.append("Uses CSS custom properties (var(--...)) stripped in many webmail clients")

    # 2. ADA / EAA Accessibility Checks
    a11y_issues: list[str] = []
    imgs_missing_alt = len(re.findall(r"<img(?![^>]*\balt=)[^>]*>", html_src, re.I))
    if imgs_missing_alt > 0:
        a11y_issues.append(f"{imgs_missing_alt} image(s) missing descriptive alt attribute (WCAG 1.1.1)")
    empty_links = len(re.findall(r"<a\b[^>]*>\s*</a>", html_src, re.I))
    if empty_links > 0:
        a11y_issues.append(f"{empty_links} empty anchor tag(s) with no accessible link text (WCAG 2.4.4)")
    if html_src and not re.search(r"<h[1-3]\b", html_src, re.I):
        a11y_issues.append("No structural heading (<h1>-<h3>) detected for screen-reader navigation")

    # 3. Unreplaced Template Variables
    template_tokens = sorted(set(re.findall(r"\{\{[a-zA-Z0-9_.\s-]+\}\}|\$\{[a-zA-Z0-9_.]+\}", combined)))

    # 4. Technical & Hidden Header Trace (BCC, Received hops, X-* headers)
    hdrs = raw_headers or {}
    bcc_present = [k for k in hdrs if k.lower() in ("bcc", "resent-bcc", "x-original-to", "delivered-to")]
    links = extract_verification_links(html_src, text_src)

    score = 100
    score -= min(30, len(css_issues) * 10)
    score -= min(30, len(a11y_issues) * 10)
    score -= min(30, len(template_tokens) * 15)
    if (spam_score or 0) >= 6.0:
        score -= 15

    return {
        "qa_score": max(0, score),
        "html_css_issues": css_issues,
        "accessibility_issues": a11y_issues,
        "unreplaced_template_tokens": template_tokens[:20],
        "verification_links": links[:10],
        "auth_summary": {"spf": spf_status, "dkim": dkim_status, "dmarc": dmarc_status},
        "spam_score": spam_score,
        "technical_headers": {
            "bcc_or_delivery_headers": {k: hdrs[k] for k in bcc_present},
            "all_headers_count": len(hdrs),
        },
    }

