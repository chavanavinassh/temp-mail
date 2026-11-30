"""
Security package: Antivirus, Spam Scanning, and CAPTCHA verification.
"""
from security.antivirus import async_scan_bytes, parse_clamd_response, scan_bytes
from security.attachment_text import extract_attachment_text
from security.captcha import verify_turnstile_token
from security.email_intelligence import (
    analyze_inbound_links_and_trust,
    apply_json_schema_extractor,
    classify_email_category,
    detect_phishing_links,
    extract_advanced_auth_signals,
    extract_auth_signals,
    extract_household_cards,
    extract_otp_details,
    extract_verification_links,
    generate_email_summary,
    match_body_regex,
    run_qa_audit,
)
from security.encryption import decrypt_secret, encrypt_secret
from security.spam_scanner import async_scan_email, scan_email
from security.tracking_pixel_stripper import is_tracking_pixel, strip_tracking_pixels

__all__ = [
    "analyze_inbound_links_and_trust",
    "apply_json_schema_extractor",
    "async_scan_bytes",
    "async_scan_email",
    "classify_email_category",
    "decrypt_secret",
    "detect_phishing_links",
    "encrypt_secret",
    "extract_advanced_auth_signals",
    "extract_attachment_text",
    "extract_auth_signals",
    "extract_household_cards",
    "extract_otp_details",
    "extract_verification_links",
    "generate_email_summary",
    "is_tracking_pixel",
    "match_body_regex",
    "parse_clamd_response",
    "run_qa_audit",
    "scan_bytes",
    "scan_email",
    "strip_tracking_pixels",
    "verify_turnstile_token",
]

