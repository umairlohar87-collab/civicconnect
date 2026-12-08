"""SLA due-date calculation, overdue flagging, and automated escalation sweep."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

from .audit import append_audit
from .constants import FINAL_STATUSES, PRIORITY_SLA_FACTOR
from .db import new_id, utc_now_iso


def parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    s = ts.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def format_iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def compute_due_date(sla_days: int, priority: str, start: datetime | None = None) -> datetime:
    base = start or datetime.now(timezone.utc)
    factor = PRIORITY_SLA_FACTOR.get(priority, 1.0)
    days = max(1, round(sla_days * factor))
    return base + timedelta(days=days)


def is_overdue(status: str, due_at: str | datetime | None, now: datetime | None = None) -> bool:
    if not due_at or status in FINAL_STATUSES:
        return False
    dt = parse_iso(due_at) if isinstance(due_at, str) else due_at
    if dt is None:
        return False
    ref = now or datetime.now(timezone.utc)
    return dt < ref


def is_within_days(ts: str | datetime | None, days: float, now: datetime | None = None) -> bool:
    if not ts:
        return False
    dt = parse_iso(ts) if isinstance(ts, str) else ts
    if dt is None:
        return False
    ref = now or datetime.now(timezone.utc)
    return (ref - dt).total_seconds() <= days * 86400.0


def resolve_escalations(conn: sqlite3.Connection, complaint_id: str) -> None:
    conn.execute(
        "UPDATE escalations SET resolved_at = ? WHERE complaint_id = ? AND resolved_at IS NULL",
        (utc_now_iso(), complaint_id),
    )


def run_sla_check(conn: sqlite3.Connection, actor_user_id: str | None = None) -> int:
    """Escalates overdue open complaints without an active escalation (idempotent)."""
    now_iso = utc_now_iso()
    placeholders = ",".join("?" for _ in FINAL_STATUSES)
    overdue_rows = conn.execute(
        f"""
        SELECT c.id, c.tracking_code, c.department_id, c.due_at
        FROM complaints c
        WHERE c.due_at IS NOT NULL
          AND c.due_at < ?
          AND c.status NOT IN ({placeholders})
          AND NOT EXISTS (
              SELECT 1 FROM escalations e WHERE e.complaint_id = c.id AND e.resolved_at IS NULL
          )
        LIMIT 200
        """,
        [now_iso, *FINAL_STATUSES],
    ).fetchall()

    if not overdue_rows:
        return 0

    monitor_ids = [
        r["id"]
        for r in conn.execute("SELECT id FROM users WHERE role = 'MONITOR' AND is_active = 1").fetchall()
    ]
    created = 0
    for c in overdue_rows:
        dept_admins = [
            r["user_id"]
            for r in conn.execute(
                """
                SELECT e.user_id FROM employees e
                JOIN users u ON u.id = e.user_id
                WHERE e.department_id = ? AND e.is_active = 1 AND u.is_active = 1 AND u.role = 'DEPT_ADMIN'
                """,
                (c["department_id"],),
            ).fetchall()
        ]
        escalate_to = dept_admins[0] if dept_admins else (monitor_ids[0] if monitor_ids else None)
        if not escalate_to:
            continue

        due_date_str = str(c["due_at"])[:10]
        conn.execute(
            """
            INSERT INTO escalations (id, complaint_id, escalated_to_id, reason, escalated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                new_id(),
                c["id"],
                escalate_to,
                f"Target date {due_date_str} exceeded (automatic SLA check).",
                now_iso,
            ),
        )

        assignee_row = conn.execute(
            """
            SELECT e.user_id FROM assignments a
            JOIN employees e ON e.id = a.employee_id
            WHERE a.complaint_id = ? AND a.unassigned_at IS NULL
            LIMIT 1
            """,
            (c["id"],),
        ).fetchone()
        recipients = {u for u in [*dept_admins, *monitor_ids, assignee_row["user_id"] if assignee_row else None] if u}
        for uid in recipients:
            conn.execute(
                """
                INSERT INTO notifications (id, user_id, title, message, event_type, complaint_id, is_read, created_at)
                VALUES (?, ?, ?, ?, 'OVERDUE', ?, 0, ?)
                """,
                (
                    new_id(),
                    uid,
                    f"Overdue: {c['tracking_code']}",
                    f"Complaint {c['tracking_code']} has passed its target date and was escalated.",
                    c["id"],
                    now_iso,
                ),
            )
        append_audit(
            conn,
            actor_user_id,
            "SLA_ESCALATION",
            "Complaint",
            c["id"],
            {"automatic": actor_user_id is None},
            created_at=now_iso,
        )
        created += 1

    conn.commit()
    return created
