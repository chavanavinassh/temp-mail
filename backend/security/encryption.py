"""
Symmetric encryption utility for sensitive secrets stored at rest (e.g. Webhook HMAC secrets).

Uses AES-128-CBC with HMAC-SHA256 authenticated encryption via cryptography.fernet.Fernet.
The encryption key is deterministically derived from APP_SECRET_KEY.
Raw secrets or keys are NEVER logged.
"""
from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from config import get_settings

_settings = get_settings()


def _get_fernet() -> Fernet:
    """Derive a URL-safe 32-byte base64 Fernet key from app_secret_key."""
    key_bytes = hashlib.sha256(_settings.app_secret_key.encode("utf-8")).digest()
    fernet_key = base64.urlsafe_b64encode(key_bytes)
    return Fernet(fernet_key)


def encrypt_secret(plaintext: str) -> str:
    """Encrypt a plaintext secret string and return the base64-encoded ciphertext."""
    if not plaintext:
        raise ValueError("Cannot encrypt empty secret")
    f = _get_fernet()
    encrypted = f.encrypt(plaintext.encode("utf-8"))
    return encrypted.decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    """Decrypt a base64-encoded ciphertext string and return the original plaintext."""
    if not ciphertext:
        raise ValueError("Cannot decrypt empty ciphertext")
    f = _get_fernet()
    try:
        decrypted = f.decrypt(ciphertext.encode("utf-8"))
        return decrypted.decode("utf-8")
    except InvalidToken as err:
        raise ValueError("Failed to decrypt secret: invalid token or corrupted ciphertext") from err
