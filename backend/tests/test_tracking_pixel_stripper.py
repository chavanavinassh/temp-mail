"""
Unit tests for the Tracking Pixel Stripper security module.
"""
from security.tracking_pixel_stripper import (
    REPLACEMENT_COMMENT,
    is_tracking_pixel,
    strip_tracking_pixels,
)


def test_strip_dimension_one_pixel():
    html = '<p>Hello</p><img src="https://analytics.example.com/pixel.gif" width="1" height="1" alt="" /><p>World</p>'
    cleaned, count = strip_tracking_pixels(html)
    assert count == 1
    assert "https://analytics.example.com/pixel.gif" not in cleaned
    assert REPLACEMENT_COMMENT in cleaned
    assert "<p>Hello</p>" in cleaned
    assert "<p>World</p>" in cleaned


def test_strip_dimension_zero_pixel():
    html = '<div>Welcome!</div><img src="https://tracker.com/t.png" width="0" height="0">'
    cleaned, count = strip_tracking_pixels(html)
    assert count == 1
    assert REPLACEMENT_COMMENT in cleaned
    assert "tracker.com" not in cleaned


def test_strip_hidden_css_styles():
    # display: none
    html1 = '<img src="https://track.com/beacon1" style="display: none;">'
    cleaned1, count1 = strip_tracking_pixels(html1)
    assert count1 == 1
    assert REPLACEMENT_COMMENT in cleaned1

    # visibility: hidden
    html2 = '<img src="https://track.com/beacon2" style="visibility:hidden; border:none">'
    cleaned2, count2 = strip_tracking_pixels(html2)
    assert count2 == 1
    assert REPLACEMENT_COMMENT in cleaned2

    # opacity: 0
    html3 = '<img src="https://track.com/beacon3" style="opacity: 0">'
    cleaned3, count3 = strip_tracking_pixels(html3)
    assert count3 == 1
    assert REPLACEMENT_COMMENT in cleaned3

    # width: 1px
    html4 = '<img src="https://track.com/beacon4" style="width: 1px; height: 1px">'
    cleaned4, count4 = strip_tracking_pixels(html4)
    assert count4 == 1
    assert REPLACEMENT_COMMENT in cleaned4


def test_strip_known_tracking_beacon_urls():
    # SendGrid open beacon
    html_sg = '<img src="https://sendgrid.net/wf/open?upn=xyz123" alt="tracker">'
    cleaned_sg, count_sg = strip_tracking_pixels(html_sg)
    assert count_sg == 1
    assert REPLACEMENT_COMMENT in cleaned_sg

    # Mandrill track open
    html_md = '<img src="https://mandrillapp.com/track/open.php?u=999">'
    cleaned_md, count_md = strip_tracking_pixels(html_md)
    assert count_md == 1
    assert REPLACEMENT_COMMENT in cleaned_md

    # Base64 1x1 transparent gif
    html_b64 = '<img src="data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7">'
    cleaned_b64, count_b64 = strip_tracking_pixels(html_b64)
    assert count_b64 == 1
    assert REPLACEMENT_COMMENT in cleaned_b64


def test_preserve_legitimate_content_images():
    html = """
    <html>
      <body>
        <h1>Welcome to our Newsletter</h1>
        <img src="https://cdn.example.com/assets/header-banner.png" width="600" height="200" alt="Banner">
        <p>Check out our new products below.</p>
        <img src="https://cdn.example.com/assets/product-shot.jpg" width="400" height="300" alt="Product">
      </body>
    </html>
    """
    cleaned, count = strip_tracking_pixels(html)
    assert count == 0
    assert "header-banner.png" in cleaned
    assert "product-shot.jpg" in cleaned
    assert REPLACEMENT_COMMENT not in cleaned


def test_strip_multiple_mixed_tracking_pixels():
    html = """
    <div>
      <img src="https://cdn.example.com/logo.png" width="200" height="50" alt="Logo">
      <p>Your receipt is attached.</p>
      <img src="https://track.example.com/open.php?id=1" width="1" height="1">
      <img src="https://sendgrid.net/wf/open?u=abc" width="1" height="1">
      <img src="https://tracker.com/b" style="display:none">
    </div>
    """
    cleaned, count = strip_tracking_pixels(html)
    assert count == 3
    assert "logo.png" in cleaned
    assert cleaned.count(REPLACEMENT_COMMENT) == 3


def test_empty_and_text_only():
    assert strip_tracking_pixels("") == ("", 0)
    assert strip_tracking_pixels("Just plain text without HTML") == ("Just plain text without HTML", 0)
    assert not is_tracking_pixel('src="https://cdn.example.com/photo.jpg" width="500"')
