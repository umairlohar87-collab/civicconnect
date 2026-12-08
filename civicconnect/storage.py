"""Encrypted private file storage for complaint photos and work evidence.

Security controls:
1. Magic-byte content sniffing (JPEG/PNG/WebP only — prevents disguised scripts).
2. Size enforcement (default max 5 MB).
3. Randomized UUID filenames + basename traversal guard.
4. AES-256-GCM authenticated encryption at rest on disk (`.enc`).
"""

from __future__ import annotations

import os
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from .constants import ALLOWED_IMAGE_TYPES, EXT_FOR_MIME
from .security import STORAGE_DIR, decrypt_bytes, encrypt_bytes, sniff_image_type

UPLOAD_DIR = STORAGE_DIR / "uploads"


class UploadError(ValueError):
    """Raised when an uploaded file fails security validation."""


@dataclass(frozen=True)
class SavedUpload:
    file_path: str
    file_type: str
    size_bytes: int
    original_name: str
    is_encrypted: bool = True


def sanitize_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w.\- ]", "_", os.path.basename(name or "image"))
    return cleaned[:120] or "image"


def save_encrypted_image(data: bytes, original_name: str, max_mb: float = 5.0) -> SavedUpload:
    """Validates image magic bytes and size, then encrypts with AES-256-GCM on disk."""
    if not data:
        raise UploadError("The selected file is empty.")
    if len(data) > max_mb * 1024 * 1024:
        raise UploadError(f"Each image must be {int(max_mb)} MB or smaller.")

    sniffed = sniff_image_type(data)
    if not sniffed or sniffed not in ALLOWED_IMAGE_TYPES:
        raise UploadError("Only genuine JPEG, PNG, or WebP images are allowed (magic-byte check failed).")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    ext = EXT_FOR_MIME[sniffed]
    stored_name = f"{uuid.uuid4().hex}.{ext}.enc"
    encrypted_blob = encrypt_bytes(data, aad=stored_name.encode("utf-8"))
    (UPLOAD_DIR / stored_name).write_bytes(encrypted_blob)

    return SavedUpload(
        file_path=stored_name,
        file_type=sniffed,
        size_bytes=len(data),
        original_name=sanitize_filename(original_name),
        is_encrypted=True,
    )


def read_decrypted_image(file_path: str, is_encrypted: bool = True) -> bytes:
    """Reads and decrypts a stored image after path-traversal sanitization."""
    safe_name = os.path.basename(file_path)
    full_path = UPLOAD_DIR / safe_name
    if not full_path.exists():
        raise FileNotFoundError(f"Attachment not found: {safe_name}")
    raw = full_path.read_bytes()
    if is_encrypted:
        return decrypt_bytes(raw, aad=safe_name.encode("utf-8"))
    return raw
