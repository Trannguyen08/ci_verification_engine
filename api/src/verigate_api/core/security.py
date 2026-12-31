"""API key generation, hashing, and admin token verification."""

import hashlib
import hmac
import secrets

KEY_PREFIX = "vg_live_"


def generate_api_key() -> tuple[str, str, str]:
    """Generate a new API key returning (plaintext, sha256_hash, display_prefix)."""
    raw = secrets.token_urlsafe(32)
    plaintext = f"{KEY_PREFIX}{raw}"
    key_hash = hash_api_key(plaintext)
    prefix = plaintext[:16]
    return plaintext, key_hash, prefix


def hash_api_key(plaintext: str) -> str:
    """Compute hex SHA-256 hash of an API key."""
    return hashlib.sha256(plaintext.encode("utf-8")).hexdigest()


def verify_admin_token(provided: str, expected: str) -> bool:
    """Constant-time comparison for admin bearer token."""
    return hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))
