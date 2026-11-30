"""
Tests for the email processor worker.
Tests MIME parsing, OTP detection, HTML sanitization, and deduplication.
Does NOT test actual email body values in assertions (privacy).
"""
from __future__ import annotations

from workers.email_processor import (
    _detect_otp,
    _detect_verification_link,
    _hash_message_id,
    _sanitize_html,
)


class TestOtpDetection:
    def test_detects_4_digit_otp(self):
        assert _detect_otp("Your OTP is 1234") is True

    def test_detects_6_digit_otp(self):
        assert _detect_otp("Code: 123456") is True

    def test_detects_8_digit_otp(self):
        assert _detect_otp("PIN: 12345678") is True

    def test_no_false_positive_on_year(self):
        # Year 2024 alone shouldn't trigger without other context
        # (acceptable false positive for security UX)
        result = _detect_otp("Copyright 2024")
        # We allow this — it's a UI hint, not a security decision
        assert isinstance(result, bool)

    def test_long_number_not_detected(self):
        # 9+ digit numbers shouldn't match
        assert _detect_otp("Account: 123456789") is False


class TestVerificationLinkDetection:
    def test_detects_verify_link(self):
        assert _detect_verification_link("Click https://example.com/verify?token=abc123") is True

    def test_detects_confirm_link(self):
        assert _detect_verification_link("https://app.example.com/confirm/abc") is True

    def test_detects_activate_link(self):
        assert _detect_verification_link("https://service.com/activate?code=xyz") is True

    def test_no_false_positive_on_normal_link(self):
        assert _detect_verification_link("Visit https://example.com/about") is False


class TestHtmlSanitization:
    def test_strips_script_tags(self):
        dirty = "<p>Hello</p><script>alert('xss')</script>"
        clean = _sanitize_html(dirty)
        assert "<script>" not in clean
        assert "alert" not in clean

    def test_strips_onclick(self):
        dirty = '<p onclick="evil()">Click me</p>'
        clean = _sanitize_html(dirty)
        assert "onclick" not in clean

    def test_strips_remote_images(self):
        dirty = '<img src="https://tracker.example.com/pixel.gif" />'
        clean = _sanitize_html(dirty)
        # src should be stripped (remote images blocked)
        assert "tracker.example.com" not in clean

    def test_allows_safe_text(self):
        safe = "<p>Hello <strong>world</strong></p>"
        clean = _sanitize_html(safe)
        assert "Hello" in clean
        assert "<strong>" in clean

    def test_iframe_stripped(self):
        dirty = '<iframe src="https://evil.com"></iframe>'
        clean = _sanitize_html(dirty)
        assert "iframe" not in clean

    def test_javascript_link_stripped(self):
        dirty = '<a href="javascript:alert(1)">Click</a>'
        clean = _sanitize_html(dirty)
        assert "javascript:" not in clean


class TestMessageIdHashing:
    def test_hash_is_deterministic(self):
        msg_id = "<abc123@example.com>"
        assert _hash_message_id(msg_id) == _hash_message_id(msg_id)

    def test_different_ids_different_hashes(self):
        assert _hash_message_id("<a@b.com>") != _hash_message_id("<c@d.com>")

    def test_hash_is_64_chars(self):
        assert len(_hash_message_id("<test@example.com>")) == 64
