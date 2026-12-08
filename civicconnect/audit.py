"""Tamper-evident hash-chained audit logging."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from .db import new_id, utc_now_iso
from .security import GENESIS_HASH, compute_audit_hash, verify_audit_rows


def append_audit(
    conn: sqlite3.Connection,
    actor_user_id: str | None,
    action: str,
    entity_type: str,
    entity_id: str | None = None,
    details: dict[str, Any] | str | None = None,
    created_at: str | None = None,
) -> str:
    """Appends an immutable, SHA-256 hash-chained audit record.

    Never pass raw passwords, secret keys, or tokens in `details`.
    """
    last = conn.execute("SELECT seq, entry_hash FROM audit_logs ORDER BY seq DESC LIMIT 1").fetchone()
    next_seq = (last["seq"] + 1) if last else 1
    prev_hash = last["entry_hash"] if last else GENESIS_HASH
    ts = created_at or utc_now_iso()
    details_str = (
        None
        if details is None
        else details
        if isinstance(details, str)
        else json.dumps(details, separators=(",", ":"), sort_keys=True)
    )
    entry_hash = compute_audit_hash(
        prev_hash=prev_hash,
        created_at=ts,
        actor_user_id=actor_user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=details_str,
    )
    row_id = new_id()
    conn.execute(
        """
        INSERT INTO audit_logs (id, seq, actor_user_id, action, entity_type, entity_id, details, prev_hash, entry_hash, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (row_id, next_seq, actor_user_id, action, entity_type, entity_id, details_str, prev_hash, entry_hash, ts),
    )
    return row_id


def verify_database_audit_chain(conn: sqlite3.Connection) -> tuple[bool, int, str | None]:
    """Verifies the entire audit log hash chain from genesis to latest entry."""
    rows = [
        dict(r)
        for r in conn.execute(
            "SELECT id, seq, actor_user_id, action, entity_type, entity_id, details, prev_hash, entry_hash, created_at FROM audit_logs ORDER BY seq ASC"
        ).fetchall()
    ]
    return verify_audit_rows(rows)
