"""Information Security primitives for CivicConnect.

Implements:
1. Confidentiality:
   - Salted PBKDF2-HMAC-SHA256 password hashing (NIST SP 800-132) with
     constant-time comparison and dummy-hash timing-attack mitigation.
   - AES-256-GCM Authenticated Encryption at Rest (AEAD) for sensitive PII
     (phone numbers) and private uploaded image evidence.
2. Authentication & Session Security:
   - Stateless HMAC-SHA256 signed session tokens with expiry and tamper checks.
   - SHA-256 hashed, single-use CSPRNG password-reset tokens.
   - Fixed-window rate limiter to mitigate brute-force and DoS flooding.
3. Integrity:
   - Tamper-evident SHA-256 hash-chained audit log verification.
   - Magic-byte content sniffing for uploaded images (anti-polyglot/malware).
4. Non-guessable CSPRNG tracking codes (Crockford 30-char alphabet, 30^8 space).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

BASE_DIR = Path(__file__).resolve().parent.parent
STORAGE_DIR = BASE_DIR / "py_storage"
KEY_FILE = STORAGE_DIR / ".civic_master.key"

PBKDF2_ITERATIONS = 210_000
PBKDF2_PREFIX = "pbkdf2_sha256"
SESSION_TTL_SECONDS = 8 * 60 * 60  # 8 hours

# Crockford-style unambiguous alphabet (excludes 0/O, 1/I/L, U) -> 30 chars
TRACKING_ALPHABET = "23456789ABCDEFGHJKMNPQRSTVWXYZ"


def _load_or_create_master_key() -> bytes:
    """Loads 256-bit master key from env CIVIC_SECRET_KEY or local key file."""
    env_key = os.environ.get("CIVIC_SECRET_KEY")
    if env_key:
        return hashlib.sha256(env_key.encode("utf-8")).digest()
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    if KEY_FILE.exists():
        raw = KEY_FILE.read_bytes().strip()
        try:
            decoded = base64.urlsafe_b64decode(raw)
            if len(decoded) == 32:
                return decoded
        except Exception:
            pass
    key = secrets.token_bytes(32)
    KEY_FILE.write_bytes(base64.urlsafe_b64encode(key))
    return key


def _derive_subkey(purpose: bytes, master_key: bytes | None = None) -> bytes:
    """Derives domain-separated 256-bit subkeys via HMAC-SHA256."""
    mk = master_key if master_key is not None else _load_or_create_master_key()
    return hmac.new(mk, purpose, hashlib.sha256).digest()


# ---------------------------------------------------------------------------
# 1. Password Hashing (PBKDF2-HMAC-SHA256 + Timing-Safe Verification)
# ---------------------------------------------------------------------------


def hash_password(password: str, iterations: int = PBKDF2_ITERATIONS) -> str:
    """Hashes a password using salted PBKDF2-HMAC-SHA256."""
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    salt_b64 = base64.b64encode(salt).decode("ascii")
    dk_b64 = base64.b64encode(dk).decode("ascii")
    return f"{PBKDF2_PREFIX}${iterations}${salt_b64}${dk_b64}"


# Precomputed dummy hash for constant-time user-lookup failure defense
DUMMY_PASSWORD_HASH = hash_password("DummyTimingDefense!99", iterations=PBKDF2_ITERATIONS)


def verify_password(password: str, stored_hash: str | None) -> bool:
    """Verifies a password in constant time; runs dummy verification if missing."""
    target = stored_hash or DUMMY_PASSWORD_HASH
    try:
        prefix, iter_str, salt_b64, dk_b64 = target.split("$", 3)
        if prefix != PBKDF2_PREFIX:
            return False
        iterations = int(iter_str)
        salt = base64.b64decode(salt_b64)
        expected_dk = base64.b64decode(dk_b64)
        actual_dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        ok = hmac.compare_digest(actual_dk, expected_dk)
        return ok and stored_hash is not None
    except Exception:
        return False


# ---------------------------------------------------------------------------
# 2. Authenticated Encryption at Rest (AES-256-GCM)
# ---------------------------------------------------------------------------


def encrypt_bytes(plaintext: bytes, aad: bytes = b"", key: bytes | None = None) -> bytes:
    """Encrypts bytes using AES-256-GCM with a random 96-bit nonce."""
    aes_key = _derive_subkey(b"civicconnect-aes256gcm-v1", key)
    nonce = secrets.token_bytes(12)
    ct = AESGCM(aes_key).encrypt(nonce, plaintext, aad or None)
    return nonce + ct  # 12B nonce + ciphertext + 16B GCM auth tag


def decrypt_bytes(blob: bytes, aad: bytes = b"", key: bytes | None = None) -> bytes:
    """Decrypts and authenticates AES-256-GCM payload; raises on tampering."""
    if len(blob) < 28:
        raise ValueError("Ciphertext too short or corrupted.")
    aes_key = _derive_subkey(b"civicconnect-aes256gcm-v1", key)
    nonce, ct = blob[:12], blob[12:]
    return AESGCM(aes_key).decrypt(nonce, ct, aad or None)


def encrypt_text(plaintext: str | None, context: str = "pii") -> str | None:
    """Encrypts sensitive text into a URL-safe AES-256-GCM token string."""
    if not plaintext:
        return None
    encrypted = encrypt_bytes(plaintext.encode("utf-8"), aad=context.encode("utf-8"))
    return "enc:v1:" + base64.urlsafe_b64encode(encrypted).decode("ascii")


def decrypt_text(token: str | None, context: str = "pii") -> str | None:
    """Decrypts an encrypted text field; returns plain string if legacy unencrypted."""
    if not token:
        return None
    if not token.startswith("enc:v1:"):
        return token
    raw = base64.urlsafe_b64decode(token[7:].encode("ascii"))
    return decrypt_bytes(raw, aad=context.encode("utf-8")).decode("utf-8")


def mask_phone(phone: str | None) -> str:
    """Masks phone number for privacy-preserving UI display."""
    if not phone:
        return "—"
    digits = [c for c in phone if c.isdigit()]
    if len(digits) < 4:
        return "****"
    return f"***-***-{''.join(digits[-4:])}"


# ---------------------------------------------------------------------------
# 3. Signed Session Tokens (HMAC-SHA256) & Reset Tokens
# ---------------------------------------------------------------------------


def create_session_token(user_id: str, ttl_seconds: int = SESSION_TTL_SECONDS, key: bytes | None = None) -> str:
    """Creates a signed HMAC-SHA256 session token with expiration timestamp."""
    now = int(time.time())
    payload = {"sub": user_id, "iat": now, "exp": now + ttl_seconds, "jti": secrets.token_hex(8)}
    payload_b64 = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii")
    sig_key = _derive_subkey(b"civicconnect-session-hmac-v1", key)
    sig = hmac.new(sig_key, payload_b64.encode("ascii"), hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).decode("ascii")
    return f"{payload_b64}.{sig_b64}"


def verify_session_token(token: str | None, key: bytes | None = None) -> str | None:
    """Verifies HMAC signature and expiration; returns user_id or None."""
    if not token or "." not in token:
        return None
    try:
        payload_b64, sig_b64 = token.split(".", 1)
        sig_key = _derive_subkey(b"civicconnect-session-hmac-v1", key)
        expected_sig = hmac.new(sig_key, payload_b64.encode("ascii"), hashlib.sha256).digest()
        actual_sig = base64.urlsafe_b64decode(sig_b64.encode("ascii"))
        if not hmac.compare_digest(expected_sig, actual_sig):
            return None
        payload = json.loads(base64.urlsafe_b64decode(payload_b64.encode("ascii")).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        sub = payload.get("sub")
        return sub if isinstance(sub, str) and sub else None
    except Exception:
        return None


def sha256_hex(value: str) -> str:
    """Computes SHA-256 hex digest (used for reset tokens and hash chains)."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def generate_reset_token() -> tuple[str, str]:
    """Returns (raw_token_for_user, sha256_hash_for_db)."""
    raw = secrets.token_urlsafe(32)
    return raw, sha256_hex(raw)


# ---------------------------------------------------------------------------
# 4. CSPRNG Tracking Codes
# ---------------------------------------------------------------------------


def generate_tracking_code() -> str:
    """Generates non-guessable CSPRNG tracking ref, e.g. CC-7KQ2-M9XD."""
    chars = "".join(secrets.choice(TRACKING_ALPHABET) for _ in range(8))
    return f"CC-{chars[:4]}-{chars[4:]}"


def normalize_tracking_code(code: str) -> str:
    return "".join(code.strip().upper().split())


# ---------------------------------------------------------------------------
# 5. In-Memory Fixed-Window Rate Limiter (Brute-force / DoS Mitigation)
# ---------------------------------------------------------------------------

_RATE_BUCKETS: dict[str, tuple[int, float]] = {}


def rate_limit(key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
    """Fixed-window rate limiter returning (allowed, retry_after_seconds)."""
    now = time.time()
    bucket = _RATE_BUCKETS.get(key)
    if bucket is None or bucket[1] <= now:
        _RATE_BUCKETS[key] = (1, now + window_seconds)
        return True, 0
    count, reset_at = bucket
    if count >= limit:
        return False, max(1, int(reset_at - now + 0.999))
    _RATE_BUCKETS[key] = (count + 1, reset_at)
    return True, 0


def reset_rate_limits() -> None:
    """Clears rate limit buckets (used in automated tests)."""
    _RATE_BUCKETS.clear()


# ---------------------------------------------------------------------------
# 6. Tamper-Evident Audit Log Hash Chain
# ---------------------------------------------------------------------------

GENESIS_HASH = "0" * 64


def compute_audit_hash(
    prev_hash: str,
    created_at: str,
    actor_user_id: str | None,
    action: str,
    entity_type: str,
    entity_id: str | None,
    details: str | None,
) -> str:
    """Computes deterministic SHA-256 chain hash for an audit log entry."""
    canonical = json.dumps(
        {
            "prev": prev_hash,
            "at": created_at,
            "actor": actor_user_id or "",
            "action": action,
            "entityType": entity_type,
            "entityId": entity_id or "",
            "details": details or "",
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def verify_audit_rows(rows: list[dict[str, Any]]) -> tuple[bool, int, str | None]:
    """Walks audit rows ordered oldest->newest to detect tampering or deletion.

    Returns (is_valid, checked_count, error_message).
    """
    expected_prev = GENESIS_HASH
    for idx, row in enumerate(rows):
        if row.get("prev_hash") != expected_prev:
            return (
                False,
                idx,
                f"Chain break at entry #{idx + 1} (id={row.get('id')}): expected prev_hash={expected_prev[:12]}..., got {str(row.get('prev_hash'))[:12]}...",
            )
        recomputed = compute_audit_hash(
            prev_hash=row["prev_hash"],
            created_at=row["created_at"],
            actor_user_id=row.get("actor_user_id"),
            action=row["action"],
            entity_type=row["entity_type"],
            entity_id=row.get("entity_id"),
            details=row.get("details"),
        )
        if not hmac.compare_digest(recomputed, row.get("entry_hash", "")):
            return (
                False,
                idx,
                f"Payload tampered at entry #{idx + 1} (id={row.get('id')}, action={row.get('action')}): hash mismatch!",
            )
        expected_prev = row["entry_hash"]
    return True, len(rows), None


# ---------------------------------------------------------------------------
# 7. Magic-Byte File Content Sniffing
# ---------------------------------------------------------------------------


def sniff_image_type(data: bytes) -> str | None:
    """Validates actual file magic bytes rather than trusting extension/MIME."""
    if len(data) >= 3 and data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if len(data) >= 8 and data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None
