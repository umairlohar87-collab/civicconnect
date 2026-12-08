"""Application service layer for CivicConnect.

Every state-changing operation enforces:
- Authentication & role authorization (`require_user`)
- Record-level scoping (`can_view_complaint`, `can_manage_department`)
- Strict input validation (`validation.py`)
- State machine transition check (`workflow.py`) + optimistic concurrency
- Transactional DB updates + immutable SHA-256 hash-chained audit logs
"""

from __future__ import annotations

import csv
import io
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from .audit import append_audit
from .constants import OPEN_STATUSES, PRIORITY_LABELS, ROLES, SETTING_DEFAULTS, STATUS_SHORT
from .db import new_id, transaction, utc_now_iso
from .duplicates import find_possible_duplicate, get_number_setting
from .rbac import (
    AuthorizationError,
    CurrentUser,
    can_manage_department,
    can_view_complaint,
    complaint_scope_sql,
    load_user_by_id,
    require_user,
)
from .security import (
    create_session_token,
    encrypt_text,
    generate_reset_token,
    generate_tracking_code,
    hash_password,
    mask_phone,
    normalize_tracking_code,
    rate_limit,
    sha256_hex,
    verify_password,
)
from .sla import compute_due_date, format_iso, is_overdue, is_within_days, resolve_escalations
from .storage import save_encrypted_image
from .validation import (
    ValidationError,
    validate_complaint_input,
    validate_email,
    validate_optional_text,
    validate_password,
    validate_phone,
    validate_priority,
    validate_role,
    validate_trimmed,
)
from .workflow import can_transition


class ServiceError(ValueError):
    """Domain or business-rule error suitable for displaying to the user."""


# ---------------------------------------------------------------------------
# Notification & Transition Helpers
# ---------------------------------------------------------------------------


def _notify(
    conn: sqlite3.Connection,
    user_ids: list[str | None],
    title: str,
    message: str,
    event_type: str,
    complaint_id: str | None = None,
) -> None:
    now = utc_now_iso()
    for uid in {u for u in user_ids if u}:
        conn.execute(
            """
            INSERT INTO notifications (id, user_id, title, message, event_type, complaint_id, is_read, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (new_id(), uid, title, message, event_type, complaint_id, now),
        )


def _dept_admin_ids(conn: sqlite3.Connection, department_id: str) -> list[str]:
    rows = conn.execute(
        """
        SELECT e.user_id FROM employees e
        JOIN users u ON u.id = e.user_id
        WHERE e.department_id = ? AND e.is_active = 1 AND u.is_active = 1 AND u.role = 'DEPT_ADMIN'
        """,
        (department_id,),
    ).fetchall()
    return [r["user_id"] for r in rows]


def _current_assignee_user_id(conn: sqlite3.Connection, complaint_id: str) -> str | None:
    row = conn.execute(
        """
        SELECT e.user_id FROM assignments a
        JOIN employees e ON e.id = a.employee_id
        WHERE a.complaint_id = ? AND a.unassigned_at IS NULL
        LIMIT 1
        """,
        (complaint_id,),
    ).fetchone()
    return row["user_id"] if row else None


def _end_active_assignments(conn: sqlite3.Connection, complaint_id: str) -> None:
    conn.execute(
        "UPDATE assignments SET unassigned_at = ? WHERE complaint_id = ? AND unassigned_at IS NULL",
        (utc_now_iso(), complaint_id),
    )


def _transition(
    conn: sqlite3.Connection,
    complaint_id: str,
    old_status: str,
    to_status: str,
    actor: CurrentUser,
    reason: str | None = None,
    extra_updates: dict[str, Any] | None = None,
) -> None:
    if not can_transition(old_status, to_status, actor.role):
        old_lbl = STATUS_SHORT.get(old_status, old_status)
        new_lbl = STATUS_SHORT.get(to_status, to_status)
        raise ServiceError(f'Cannot move a complaint from "{old_lbl}" to "{new_lbl}" as {actor.role}.')

    now = utc_now_iso()
    updates: dict[str, Any] = {"status": to_status, "updated_at": now}
    if extra_updates:
        updates.update(extra_updates)

    set_clauses = ", ".join(f"{col} = ?" for col in updates.keys())
    params = [*updates.values(), complaint_id, old_status]
    cur = conn.execute(
        f"UPDATE complaints SET {set_clauses} WHERE id = ? AND status = ?",
        params,
    )
    if cur.rowcount == 0:
        raise ServiceError("Complaint status changed concurrently. Please refresh and try again.")

    conn.execute(
        """
        INSERT INTO status_history (id, complaint_id, old_status, new_status, changed_by_id, reason, changed_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (new_id(), complaint_id, old_status, to_status, actor.id, reason, now),
    )
    append_audit(
        conn,
        actor.id,
        "STATUS_CHANGE",
        "Complaint",
        complaint_id,
        {"from": old_status, "to": to_status},
        created_at=now,
    )


# ---------------------------------------------------------------------------
# Authentication Services
# ---------------------------------------------------------------------------


def register_citizen(
    conn: sqlite3.Connection,
    full_name: str,
    email: str,
    phone: str | None,
    password: str,
    confirm_password: str,
    client_key: str = "local",
) -> tuple[CurrentUser, str]:
    allowed, retry = rate_limit(f"register:{client_key}", 10, 3600)
    if not allowed:
        raise ServiceError(f"Too many registrations. Please try again in {retry}s.")

    clean_name = validate_trimmed(full_name, 2, 100, "Full name")
    clean_email = validate_email(email)
    clean_phone = validate_phone(phone)
    clean_pw = validate_password(password)
    if clean_pw != confirm_password:
        raise ValidationError("Passwords do not match.")

    exists = conn.execute("SELECT id FROM users WHERE email = ?", (clean_email,)).fetchone()
    if exists:
        raise ServiceError("An account with this email already exists.")

    uid = new_id()
    now = utc_now_iso()
    pw_hash = hash_password(clean_pw)
    phone_enc = encrypt_text(clean_phone, context="user_phone") if clean_phone else None
    phone_mask = mask_phone(clean_phone) if clean_phone else None

    with transaction(conn):
        conn.execute(
            """
            INSERT INTO users (id, full_name, email, phone_encrypted, phone_masked, password_hash, role, is_active, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 'CITIZEN', 1, ?, ?)
            """,
            (uid, clean_name, clean_email, phone_enc, phone_mask, pw_hash, now, now),
        )
        append_audit(conn, uid, "REGISTER", "User", uid, {"role": "CITIZEN"}, created_at=now)

    user = load_user_by_id(conn, uid)
    assert user is not None
    return user, create_session_token(uid)


def login_user(
    conn: sqlite3.Connection, email: str, password: str, client_key: str = "local"
) -> tuple[CurrentUser, str]:
    clean_email = validate_email(email)
    if not password:
        raise ValidationError("Password is required.")

    allowed, retry = rate_limit(f"login:{client_key}:{clean_email}", 8, 900)
    if not allowed:
        mins = max(1, (retry + 59) // 60)
        raise ServiceError(f"Too many sign-in attempts. Try again in {mins} minute(s).")

    row = conn.execute("SELECT id, password_hash, is_active FROM users WHERE email = ?", (clean_email,)).fetchone()
    valid = verify_password(password, row["password_hash"] if row else None)
    if not row or not valid:
        with transaction(conn):
            append_audit(conn, row["id"] if row else None, "LOGIN_FAILED", "User", row["id"] if row else None)
        raise ServiceError("Incorrect email or password.")

    if not row["is_active"]:
        raise ServiceError("This account has been deactivated. Contact the administrator.")

    with transaction(conn):
        append_audit(conn, row["id"], "LOGIN", "User", row["id"])

    user = load_user_by_id(conn, row["id"])
    assert user is not None
    return user, create_session_token(user.id)


def request_password_reset(conn: sqlite3.Connection, email: str, client_key: str = "local") -> str | None:
    clean_email = validate_email(email)
    allowed, _ = rate_limit(f"forgot:{client_key}", 5, 900)
    if not allowed:
        raise ServiceError("Too many reset requests. Please try again later.")

    row = conn.execute("SELECT id, is_active FROM users WHERE email = ?", (clean_email,)).fetchone()
    if not row or not row["is_active"]:
        return None

    raw_token, token_hash = generate_reset_token()
    now = datetime.now(timezone.utc)
    expires = format_iso(now + timedelta(minutes=30))
    with transaction(conn):
        conn.execute(
            """
            INSERT INTO password_reset_tokens (id, user_id, token_hash, expires_at, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (new_id(), row["id"], token_hash, expires, format_iso(now)),
        )
        append_audit(conn, row["id"], "PASSWORD_RESET_REQUESTED", "User", row["id"])
    return raw_token


def reset_password_with_token(
    conn: sqlite3.Connection, raw_token: str, new_password: str, confirm_password: str
) -> None:
    clean_pw = validate_password(new_password)
    if clean_pw != confirm_password:
        raise ValidationError("Passwords do not match.")
    token_hash = sha256_hex(raw_token.strip())
    rec = conn.execute(
        "SELECT id, user_id, expires_at, used_at FROM password_reset_tokens WHERE token_hash = ?",
        (token_hash,),
    ).fetchone()
    now_iso = utc_now_iso()
    if not rec or rec["used_at"] is not None or rec["expires_at"] < now_iso:
        raise ServiceError("This reset token is invalid or has expired.")

    with transaction(conn):
        conn.execute(
            "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
            (hash_password(clean_pw), now_iso, rec["user_id"]),
        )
        conn.execute("UPDATE password_reset_tokens SET used_at = ? WHERE id = ?", (now_iso, rec["id"]))
        append_audit(conn, rec["user_id"], "PASSWORD_RESET", "User", rec["user_id"], created_at=now_iso)


def update_profile(conn: sqlite3.Connection, actor: CurrentUser | None, full_name: str, phone: str | None) -> None:
    user = require_user(actor)
    clean_name = validate_trimmed(full_name, 2, 100, "Full name")
    clean_phone = validate_phone(phone)
    now = utc_now_iso()
    phone_enc = encrypt_text(clean_phone, context="user_phone") if clean_phone else None
    phone_mask = mask_phone(clean_phone) if clean_phone else None
    with transaction(conn):
        conn.execute(
            "UPDATE users SET full_name = ?, phone_encrypted = ?, phone_masked = ?, updated_at = ? WHERE id = ?",
            (clean_name, phone_enc, phone_mask, now, user.id),
        )
        append_audit(conn, user.id, "PROFILE_UPDATED", "User", user.id, created_at=now)


def change_password(
    conn: sqlite3.Connection, actor: CurrentUser | None, current_pw: str, new_pw: str, confirm_pw: str
) -> None:
    user = require_user(actor)
    row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user.id,)).fetchone()
    if not row or not verify_password(current_pw, row["password_hash"]):
        raise ServiceError("Current password is incorrect.")
    clean_pw = validate_password(new_pw)
    if clean_pw != confirm_pw:
        raise ValidationError("New passwords do not match.")
    now = utc_now_iso()
    with transaction(conn):
        conn.execute(
            "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
            (hash_password(clean_pw), now, user.id),
        )
        append_audit(conn, user.id, "PASSWORD_CHANGED", "User", user.id, created_at=now)


# ---------------------------------------------------------------------------
# Citizen Complaint Services
# ---------------------------------------------------------------------------


def submit_complaint(
    conn: sqlite3.Connection,
    actor: CurrentUser | None,
    title: str,
    description: str,
    category_id: str,
    area: str,
    address_text: str,
    latitude: float | None = None,
    longitude: float | None = None,
    photos: list[tuple[bytes, str]] | None = None,
) -> tuple[str, str]:
    user = require_user(actor, ["CITIZEN"])
    allowed, retry = rate_limit(f"submit:{user.id}", 5, 600)
    if not allowed:
        raise ServiceError(f"You are submitting too quickly. Wait {max(1, (retry + 59) // 60)} min.")

    data = validate_complaint_input(title, description, category_id, area, address_text, latitude, longitude)
    cat = conn.execute(
        """
        SELECT c.*, d.is_active AS dept_active
        FROM categories c
        JOIN departments d ON d.id = c.department_id
        WHERE c.id = ? AND c.is_active = 1 AND d.is_active = 1
        """,
        (data["category_id"],),
    ).fetchone()
    if not cat:
        raise ServiceError("Choose an active, valid category.")

    photo_list = photos or []
    if len(photo_list) > 3:
        raise ServiceError("You can attach at most 3 photos.")
    max_mb = get_number_setting(conn, "maxUploadMB", 5.0)
    saved_uploads = [save_encrypted_image(raw, fname, max_mb) for raw, fname in photo_list]

    dup_id = find_possible_duplicate(
        conn,
        category_id=cat["id"],
        area=data["area"],
        title=data["title"],
        latitude=data["latitude"],
        longitude=data["longitude"],
    )

    priority = cat["default_priority"]
    now_dt = datetime.now(timezone.utc)
    now_iso = format_iso(now_dt)
    due_iso = format_iso(compute_due_date(cat["sla_days"], priority, now_dt))

    cid = new_id()
    tracking = generate_tracking_code()
    for _ in range(5):
        exists = conn.execute("SELECT 1 FROM complaints WHERE tracking_code = ?", (tracking,)).fetchone()
        if not exists:
            break
        tracking = generate_tracking_code()

    with transaction(conn):
        conn.execute(
            """
            INSERT INTO complaints (
                id, tracking_code, citizen_id, category_id, department_id, title, description,
                address_text, area, latitude, longitude, priority, status,
                possible_duplicate_of_id, created_at, updated_at, due_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'SUBMITTED', ?, ?, ?, ?)
            """,
            (
                cid,
                tracking,
                user.id,
                cat["id"],
                cat["department_id"],
                data["title"],
                data["description"],
                data["address_text"],
                data["area"],
                data["latitude"],
                data["longitude"],
                priority,
                dup_id,
                now_iso,
                now_iso,
                due_iso,
            ),
        )
        for up in saved_uploads:
            conn.execute(
                """
                INSERT INTO complaint_attachments (
                    id, complaint_id, file_path, file_type, original_name, size_bytes, kind, is_encrypted, uploaded_by_id, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'COMPLAINT_PHOTO', 1, ?, ?)
                """,
                (new_id(), cid, up.file_path, up.file_type, up.original_name, up.size_bytes, user.id, now_iso),
            )
        conn.execute(
            """
            INSERT INTO status_history (id, complaint_id, old_status, new_status, changed_by_id, reason, changed_at)
            VALUES (?, ?, NULL, 'SUBMITTED', ?, 'Complaint submitted by citizen', ?)
            """,
            (new_id(), cid, user.id, now_iso),
        )
        _notify(
            conn,
            [user.id],
            "Complaint received",
            f'Your complaint "{data["title"]}" was received. Tracking reference: {tracking}.',
            "SUBMITTED",
            cid,
        )
        _notify(
            conn,
            _dept_admin_ids(conn, cat["department_id"]),
            f"New complaint {tracking}",
            f'A new "{cat["name"]}" complaint in {data["area"]} is waiting for review.'
            + (" Possible duplicate flagged." if dup_id else ""),
            "SUBMITTED",
            cid,
        )
        append_audit(
            conn,
            user.id,
            "COMPLAINT_SUBMITTED",
            "Complaint",
            cid,
            {"category": cat["name"], "photos": len(saved_uploads)},
            created_at=now_iso,
        )

    return cid, tracking


def provide_info(
    conn: sqlite3.Connection,
    actor: CurrentUser | None,
    complaint_id: str,
    response_text: str,
    photos: list[tuple[bytes, str]] | None = None,
) -> None:
    user = require_user(actor, ["CITIZEN"])
    c = conn.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
    if not c or c["citizen_id"] != user.id:
        raise ServiceError("Complaint not found.")
    clean_resp = validate_trimmed(response_text, 5, 1000, "Your response")

    photo_list = (photos or [])[:3]
    max_mb = get_number_setting(conn, "maxUploadMB", 5.0)
    saved = [save_encrypted_image(raw, fname, max_mb) for raw, fname in photo_list]
    now = utc_now_iso()

    with transaction(conn):
        _transition(
            conn,
            c["id"],
            c["status"],
            "UNDER_REVIEW",
            user,
            reason=f"Citizen provided information: {clean_resp}",
            extra_updates={"info_request": None},
        )
        for up in saved:
            conn.execute(
                """
                INSERT INTO complaint_attachments (
                    id, complaint_id, file_path, file_type, original_name, size_bytes, kind, is_encrypted, uploaded_by_id, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'COMPLAINT_PHOTO', 1, ?, ?)
                """,
                (new_id(), c["id"], up.file_path, up.file_type, up.original_name, up.size_bytes, user.id, now),
            )
        _notify(
            conn,
            _dept_admin_ids(conn, c["department_id"]),
            f"Information provided – {c['tracking_code']}",
            "The citizen responded to your information request. The complaint is back in the review queue.",
            "STATUS_CHANGED",
            c["id"],
        )


def submit_feedback(
    conn: sqlite3.Connection, actor: CurrentUser | None, complaint_id: str, rating: int, comment: str | None = None
) -> None:
    user = require_user(actor, ["CITIZEN"])
    c = conn.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
    if not c or c["citizen_id"] != user.id:
        raise ServiceError("Complaint not found.")
    if c["status"] != "CLOSED":
        raise ServiceError("Feedback can be given once the complaint is closed.")
    if not (1 <= int(rating) <= 5):
        raise ValidationError("Rating must be between 1 and 5.")
    clean_comment = validate_optional_text(comment, 1000)

    exists = conn.execute(
        "SELECT 1 FROM feedback WHERE complaint_id = ? AND cycle = ?", (c["id"], c["reopen_count"])
    ).fetchone()
    if exists:
        raise ServiceError("You have already given feedback for this closure cycle.")

    fid = new_id()
    now = utc_now_iso()
    with transaction(conn):
        conn.execute(
            """
            INSERT INTO feedback (id, complaint_id, citizen_id, rating, comment, cycle, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (fid, c["id"], user.id, int(rating), clean_comment, c["reopen_count"], now),
        )
        _notify(
            conn,
            _dept_admin_ids(conn, c["department_id"]),
            f"Feedback received – {c['tracking_code']}",
            f"The citizen rated the resolution {int(rating)}/5.",
            "FEEDBACK",
            c["id"],
        )
        append_audit(conn, user.id, "FEEDBACK_SUBMITTED", "Feedback", fid, {"rating": int(rating)}, created_at=now)


def request_reopen(conn: sqlite3.Connection, actor: CurrentUser | None, complaint_id: str, reason: str) -> None:
    user = require_user(actor, ["CITIZEN"])
    c = conn.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
    if not c or c["citizen_id"] != user.id:
        raise ServiceError("Complaint not found.")
    clean_reason = validate_trimmed(reason, 10, 1000, "Reason")
    if c["status"] != "CLOSED":
        raise ServiceError("Only closed complaints can be reopened.")

    window_days = get_number_setting(conn, "reopenWindowDays", 14.0)
    if not is_within_days(c["closed_at"], window_days):
        raise ServiceError(
            f"Reopening is only allowed within {int(window_days)} days of closure. Please submit a new complaint."
        )

    cat = conn.execute("SELECT sla_days FROM categories WHERE id = ?", (c["category_id"],)).fetchone()
    new_due = format_iso(compute_due_date(cat["sla_days"] if cat else 7, c["priority"]))
    with transaction(conn):
        _transition(
            conn,
            c["id"],
            c["status"],
            "REOPENED",
            user,
            reason=clean_reason,
            extra_updates={
                "reopen_count": c["reopen_count"] + 1,
                "closed_at": None,
                "resolved_at": None,
                "due_at": new_due,
            },
        )
        _notify(
            conn,
            _dept_admin_ids(conn, c["department_id"]),
            f"Reopened – {c['tracking_code']}",
            f'The citizen requested reopening: "{clean_reason[:140]}"',
            "REOPENED",
            c["id"],
        )


# ---------------------------------------------------------------------------
# Department Administrator Services
# ---------------------------------------------------------------------------


def _load_managed_complaint(conn: sqlite3.Connection, complaint_id: str, user: CurrentUser) -> sqlite3.Row:
    c = conn.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
    if not c or not can_manage_department(user, c["department_id"]):
        raise AuthorizationError("Complaint not found or not in your department.")
    return c


def start_review(conn: sqlite3.Connection, actor: CurrentUser | None, complaint_id: str) -> None:
    user = require_user(actor, ["DEPT_ADMIN", "SUPER_ADMIN"])
    c = _load_managed_complaint(conn, complaint_id, user)
    with transaction(conn):
        _transition(conn, c["id"], c["status"], "UNDER_REVIEW", user, reason="Review started")
        _notify(
            conn,
            [c["citizen_id"]],
            f"Under review – {c['tracking_code']}",
            "Your complaint is now being reviewed by the responsible department.",
            "STATUS_CHANGED",
            c["id"],
        )


def request_info(conn: sqlite3.Connection, actor: CurrentUser | None, complaint_id: str, reason: str) -> None:
    user = require_user(actor, ["DEPT_ADMIN", "SUPER_ADMIN"])
    c = _load_managed_complaint(conn, complaint_id, user)
    clean_reason = validate_trimmed(reason, 5, 1000, "Information request")
    with transaction(conn):
        _transition(
            conn,
            c["id"],
            c["status"],
            "NEEDS_INFO",
            user,
            reason=clean_reason,
            extra_updates={"info_request": clean_reason},
        )
        _notify(
            conn,
            [c["citizen_id"]],
            f"More information needed – {c['tracking_code']}",
            clean_reason,
            "INFO_REQUESTED",
            c["id"],
        )


def reject_complaint(conn: sqlite3.Connection, actor: CurrentUser | None, complaint_id: str, reason: str) -> None:
    user = require_user(actor, ["DEPT_ADMIN", "SUPER_ADMIN"])
    c = _load_managed_complaint(conn, complaint_id, user)
    clean_reason = validate_trimmed(reason, 10, 1000, "Rejection reason")
    with transaction(conn):
        _transition(
            conn,
            c["id"],
            c["status"],
            "REJECTED",
            user,
            reason=clean_reason,
            extra_updates={"rejection_reason": clean_reason},
        )
        _end_active_assignments(conn, c["id"])
        resolve_escalations(conn, c["id"])
        _notify(
            conn,
            [c["citizen_id"]],
            f"Complaint rejected – {c['tracking_code']}",
            f"Reason: {clean_reason}",
            "REJECTED",
            c["id"],
        )


def assign_complaint(
    conn: sqlite3.Connection,
    actor: CurrentUser | None,
    complaint_id: str,
    employee_id: str,
    priority: str,
    due_date_str: str,
    notes: str | None = None,
) -> bool:
    user = require_user(actor, ["DEPT_ADMIN", "SUPER_ADMIN"])
    c = _load_managed_complaint(conn, complaint_id, user)
    prio = validate_priority(priority)
    clean_notes = validate_optional_text(notes, 500)

    emp = conn.execute(
        """
        SELECT e.id, e.user_id, e.department_id, e.is_active AS emp_active,
               u.full_name, u.role, u.is_active AS user_active
        FROM employees e JOIN users u ON u.id = e.user_id
        WHERE e.id = ?
        """,
        (employee_id,),
    ).fetchone()
    if (
        not emp
        or not emp["emp_active"]
        or not emp["user_active"]
        or emp["role"] != "EMPLOYEE"
        or emp["department_id"] != c["department_id"]
    ):
        raise ServiceError("Choose an active field employee from this complaint's department.")

    try:
        due_dt = datetime.strptime(due_date_str.strip()[:10], "%Y-%m-%d").replace(
            hour=23, minute=59, second=59, tzinfo=timezone.utc
        )
    except ValueError as exc:
        raise ValidationError("Invalid target date.") from exc
    if due_dt < datetime.now(timezone.utc) - timedelta(days=1):
        raise ServiceError("Target date cannot be in the past.")

    due_iso = format_iso(due_dt)
    current = conn.execute(
        "SELECT employee_id FROM assignments WHERE complaint_id = ? AND unassigned_at IS NULL LIMIT 1",
        (c["id"],),
    ).fetchone()
    is_reassign = current is not None
    previous_uid = _current_assignee_user_id(conn, c["id"]) if is_reassign else None
    now = utc_now_iso()

    with transaction(conn):
        _end_active_assignments(conn, c["id"])
        conn.execute(
            """
            INSERT INTO assignments (id, complaint_id, employee_id, assigned_by_id, assigned_at, notes)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (new_id(), c["id"], employee_id, user.id, now, clean_notes),
        )
        reason = (
            f"{'Reassigned' if is_reassign else 'Assigned'} to {emp['full_name']} · priority {PRIORITY_LABELS[prio]}"
            + (f" · {clean_notes}" if clean_notes else "")
        )
        _transition(
            conn,
            c["id"],
            c["status"],
            "ASSIGNED",
            user,
            reason=reason,
            extra_updates={"priority": prio, "due_at": due_iso},
        )
        _notify(
            conn,
            [emp["user_id"]],
            f"New task – {c['tracking_code']}",
            f'You were assigned "{c["title"]}" ({PRIORITY_LABELS[prio]} priority, due {due_date_str[:10]}).',
            "ASSIGNED",
            c["id"],
        )
        if previous_uid and previous_uid != emp["user_id"]:
            _notify(
                conn,
                [previous_uid],
                f"Task reassigned – {c['tracking_code']}",
                "This complaint has been reassigned to another employee.",
                "ASSIGNED",
                c["id"],
            )
        _notify(
            conn,
            [c["citizen_id"]],
            f"Assigned – {c['tracking_code']}",
            "A field employee has been assigned to your complaint.",
            "STATUS_CHANGED",
            c["id"],
        )
        append_audit(
            conn,
            user.id,
            "COMPLAINT_REASSIGNED" if is_reassign else "COMPLAINT_ASSIGNED",
            "Complaint",
            c["id"],
            {"employeeId": employee_id, "priority": prio},
            created_at=now,
        )
    return is_reassign


def verify_and_close(
    conn: sqlite3.Connection, actor: CurrentUser | None, complaint_id: str, note: str | None = None
) -> None:
    user = require_user(actor, ["DEPT_ADMIN", "SUPER_ADMIN"])
    c = _load_managed_complaint(conn, complaint_id, user)
    clean_note = (note or "").strip()
    assignee_uid = _current_assignee_user_id(conn, c["id"])
    now = utc_now_iso()
    with transaction(conn):
        _transition(
            conn,
            c["id"],
            c["status"],
            "CLOSED",
            user,
            reason=f"Resolution verified: {clean_note}" if clean_note else "Resolution verified",
            extra_updates={"closed_at": now},
        )
        _end_active_assignments(conn, c["id"])
        resolve_escalations(conn, c["id"])
        _notify(
            conn,
            [c["citizen_id"]],
            f"Resolved & closed – {c['tracking_code']}",
            "Your complaint has been resolved and verified. Please rate the outcome or request reopening if needed.",
            "CLOSED",
            c["id"],
        )
        if assignee_uid:
            _notify(
                conn,
                [assignee_uid],
                f"Work verified – {c['tracking_code']}",
                "Your resolution was verified and the complaint is closed.",
                "VERIFIED",
                c["id"],
            )


def return_for_more_work(
    conn: sqlite3.Connection, actor: CurrentUser | None, complaint_id: str, reason: str
) -> None:
    user = require_user(actor, ["DEPT_ADMIN", "SUPER_ADMIN"])
    c = _load_managed_complaint(conn, complaint_id, user)
    clean_reason = validate_trimmed(reason, 5, 1000, "Explanation")
    assignee_uid = _current_assignee_user_id(conn, c["id"])
    if not assignee_uid:
        raise ServiceError("No active assignee. Reassign the complaint instead.")
    with transaction(conn):
        _transition(
            conn,
            c["id"],
            c["status"],
            "IN_PROGRESS",
            user,
            reason=f"Returned for more work: {clean_reason}",
            extra_updates={"resolved_at": None},
        )
        _notify(
            conn,
            [assignee_uid],
            f"Returned for more work – {c['tracking_code']}",
            clean_reason,
            "RETURNED",
            c["id"],
        )


# ---------------------------------------------------------------------------
# Field Employee Services
# ---------------------------------------------------------------------------


def _load_assigned_task(conn: sqlite3.Connection, complaint_id: str, user: CurrentUser) -> sqlite3.Row:
    if not user.employee_id:
        raise AuthorizationError("Your account is not linked to a department.")
    c = conn.execute(
        """
        SELECT c.*, cat.name AS category_name, cat.requires_evidence AS requires_evidence
        FROM complaints c
        JOIN categories cat ON cat.id = c.category_id
        WHERE c.id = ?
          AND EXISTS (
              SELECT 1 FROM assignments a
              WHERE a.complaint_id = c.id AND a.employee_id = ? AND a.unassigned_at IS NULL
          )
        """,
        (complaint_id, user.employee_id),
    ).fetchone()
    if not c:
        raise AuthorizationError("This task is not assigned to you.")
    return c


def accept_task(conn: sqlite3.Connection, actor: CurrentUser | None, complaint_id: str) -> None:
    user = require_user(actor, ["EMPLOYEE"])
    c = _load_assigned_task(conn, complaint_id, user)
    with transaction(conn):
        _transition(conn, c["id"], c["status"], "IN_PROGRESS", user, reason="Task accepted; work started")
        _notify(
            conn,
            [c["citizen_id"]],
            f"Work started – {c['tracking_code']}",
            "A field employee has started work on your complaint.",
            "STATUS_CHANGED",
            c["id"],
        )


def flag_task(conn: sqlite3.Connection, actor: CurrentUser | None, complaint_id: str, reason: str) -> None:
    user = require_user(actor, ["EMPLOYEE"])
    c = _load_assigned_task(conn, complaint_id, user)
    clean_reason = validate_trimmed(reason, 10, 1000, "Reason")
    with transaction(conn):
        _transition(
            conn,
            c["id"],
            c["status"],
            "UNDER_REVIEW",
            user,
            reason=f"Task flagged by employee: {clean_reason}",
        )
        _end_active_assignments(conn, c["id"])
        _notify(
            conn,
            _dept_admin_ids(conn, c["department_id"]),
            f"Task flagged – {c['tracking_code']}",
            f"{user.full_name}: {clean_reason}",
            "TASK_FLAGGED",
            c["id"],
        )


def add_work_update(
    conn: sqlite3.Connection,
    actor: CurrentUser | None,
    complaint_id: str,
    note: str,
    evidence: tuple[bytes, str] | None = None,
) -> None:
    user = require_user(actor, ["EMPLOYEE"])
    c = _load_assigned_task(conn, complaint_id, user)
    if c["status"] != "IN_PROGRESS":
        raise ServiceError("Accept the task before posting progress updates.")
    clean_note = validate_trimmed(note, 5, 1000, "Progress note")
    max_mb = get_number_setting(conn, "maxUploadMB", 5.0)
    saved = save_encrypted_image(evidence[0], evidence[1], max_mb) if evidence else None
    now = utc_now_iso()

    with transaction(conn):
        att_id = None
        if saved:
            att_id = new_id()
            conn.execute(
                """
                INSERT INTO complaint_attachments (
                    id, complaint_id, file_path, file_type, original_name, size_bytes, kind, is_encrypted, uploaded_by_id, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'WORK_EVIDENCE', 1, ?, ?)
                """,
                (att_id, c["id"], saved.file_path, saved.file_type, saved.original_name, saved.size_bytes, user.id, now),
            )
        conn.execute(
            """
            INSERT INTO work_updates (id, complaint_id, employee_id, progress_note, is_resolution, attachment_id, created_at)
            VALUES (?, ?, ?, ?, 0, ?, ?)
            """,
            (new_id(), c["id"], user.employee_id, clean_note, att_id, now),
        )
        _notify(
            conn,
            [c["citizen_id"]],
            f"Progress update – {c['tracking_code']}",
            clean_note[:200],
            "WORK_UPDATE",
            c["id"],
        )
        append_audit(conn, user.id, "WORK_UPDATE", "Complaint", c["id"], {"evidence": bool(att_id)}, created_at=now)


def submit_resolution(
    conn: sqlite3.Connection,
    actor: CurrentUser | None,
    complaint_id: str,
    note: str,
    evidence: tuple[bytes, str] | None = None,
) -> None:
    user = require_user(actor, ["EMPLOYEE"])
    c = _load_assigned_task(conn, complaint_id, user)
    if c["status"] != "IN_PROGRESS":
        raise ServiceError("Only in-progress tasks can be submitted for verification.")
    clean_note = validate_trimmed(note, 10, 1000, "Resolution note")

    if c["requires_evidence"] and not evidence:
        prior = conn.execute(
            "SELECT COUNT(*) AS cnt FROM complaint_attachments WHERE complaint_id = ? AND kind = 'WORK_EVIDENCE'",
            (c["id"],),
        ).fetchone()
        if not prior or prior["cnt"] == 0:
            raise ServiceError(f'Photo evidence is required for "{c["category_name"]}" complaints.')

    max_mb = get_number_setting(conn, "maxUploadMB", 5.0)
    saved = save_encrypted_image(evidence[0], evidence[1], max_mb) if evidence else None
    now = utc_now_iso()

    with transaction(conn):
        att_id = None
        if saved:
            att_id = new_id()
            conn.execute(
                """
                INSERT INTO complaint_attachments (
                    id, complaint_id, file_path, file_type, original_name, size_bytes, kind, is_encrypted, uploaded_by_id, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'WORK_EVIDENCE', 1, ?, ?)
                """,
                (att_id, c["id"], saved.file_path, saved.file_type, saved.original_name, saved.size_bytes, user.id, now),
            )
        conn.execute(
            """
            INSERT INTO work_updates (id, complaint_id, employee_id, progress_note, is_resolution, attachment_id, created_at)
            VALUES (?, ?, ?, ?, 1, ?, ?)
            """,
            (new_id(), c["id"], user.employee_id, clean_note, att_id, now),
        )
        _transition(
            conn,
            c["id"],
            c["status"],
            "RESOLVED",
            user,
            reason=f"Work completed: {clean_note}",
            extra_updates={"resolved_at": now},
        )
        _notify(
            conn,
            _dept_admin_ids(conn, c["department_id"]),
            f"Awaiting verification – {c['tracking_code']}",
            f"{user.full_name} submitted the work for verification.",
            "RESOLVED",
            c["id"],
        )
        _notify(
            conn,
            [c["citizen_id"]],
            f"Work completed – {c['tracking_code']}",
            "The work has been completed and is awaiting verification by the department.",
            "RESOLVED",
            c["id"],
        )


# ---------------------------------------------------------------------------
# Super Admin Services
# ---------------------------------------------------------------------------


def save_department(
    conn: sqlite3.Connection,
    actor: CurrentUser | None,
    name: str,
    description: str | None = None,
    contact_details: str | None = None,
    dept_id: str | None = None,
) -> str:
    user = require_user(actor, ["SUPER_ADMIN"])
    clean_name = validate_trimmed(name, 2, 100, "Department name")
    clean_desc = validate_optional_text(description, 500)
    clean_contact = validate_optional_text(contact_details, 200)
    now = utc_now_iso()

    try:
        with transaction(conn):
            if dept_id:
                conn.execute(
                    "UPDATE departments SET name = ?, description = ?, contact_details = ? WHERE id = ?",
                    (clean_name, clean_desc, clean_contact, dept_id),
                )
                append_audit(conn, user.id, "DEPARTMENT_UPDATED", "Department", dept_id, {"name": clean_name}, now)
                return dept_id
            did = new_id()
            conn.execute(
                "INSERT INTO departments (id, name, description, contact_details, is_active, created_at) VALUES (?, ?, ?, ?, 1, ?)",
                (did, clean_name, clean_desc, clean_contact, now),
            )
            append_audit(conn, user.id, "DEPARTMENT_CREATED", "Department", did, {"name": clean_name}, now)
            return did
    except sqlite3.IntegrityError as exc:
        raise ServiceError("A department with that name already exists.") from exc


def toggle_department(conn: sqlite3.Connection, actor: CurrentUser | None, dept_id: str) -> bool:
    user = require_user(actor, ["SUPER_ADMIN"])
    dept = conn.execute("SELECT id, is_active FROM departments WHERE id = ?", (dept_id,)).fetchone()
    if not dept:
        raise ServiceError("Department not found.")
    if dept["is_active"]:
        active_cats = conn.execute(
            "SELECT COUNT(*) AS cnt FROM categories WHERE department_id = ? AND is_active = 1", (dept_id,)
        ).fetchone()
        if active_cats and active_cats["cnt"] > 0:
            raise ServiceError(f"Re-map or deactivate its {active_cats['cnt']} active categories first.")
    new_active = 0 if dept["is_active"] else 1
    with transaction(conn):
        conn.execute("UPDATE departments SET is_active = ? WHERE id = ?", (new_active, dept_id))
        append_audit(
            conn, user.id, "DEPARTMENT_ACTIVATED" if new_active else "DEPARTMENT_DEACTIVATED", "Department", dept_id
        )
    return bool(new_active)


def save_category(
    conn: sqlite3.Connection,
    actor: CurrentUser | None,
    name: str,
    department_id: str,
    default_priority: str,
    sla_days: int,
    requires_evidence: bool,
    keywords: str | None = None,
    description: str | None = None,
    category_id: str | None = None,
) -> str:
    user = require_user(actor, ["SUPER_ADMIN"])
    clean_name = validate_trimmed(name, 2, 100, "Category name")
    prio = validate_priority(default_priority)
    sla = int(sla_days)
    if not (1 <= sla <= 365):
        raise ValidationError("SLA days must be between 1 and 365.")
    dept = conn.execute("SELECT id FROM departments WHERE id = ? AND is_active = 1", (department_id,)).fetchone()
    if not dept:
        raise ServiceError("Choose an active department.")
    clean_kw = validate_optional_text(keywords, 500) or ""
    clean_desc = validate_optional_text(description, 500)
    now = utc_now_iso()

    try:
        with transaction(conn):
            if category_id:
                before = conn.execute("SELECT department_id FROM categories WHERE id = ?", (category_id,)).fetchone()
                conn.execute(
                    """
                    UPDATE categories
                    SET name = ?, description = ?, department_id = ?, default_priority = ?,
                        sla_days = ?, requires_evidence = ?, keywords = ?
                    WHERE id = ?
                    """,
                    (clean_name, clean_desc, department_id, prio, sla, 1 if requires_evidence else 0, clean_kw, category_id),
                )
                details: dict[str, Any] = {"name": clean_name}
                if before and before["department_id"] != department_id:
                    details["routingChanged"] = {"from": before["department_id"], "to": department_id}
                append_audit(conn, user.id, "CATEGORY_UPDATED", "Category", category_id, details, now)
                return category_id
            cid = new_id()
            conn.execute(
                """
                INSERT INTO categories (
                    id, name, description, department_id, default_priority, sla_days, requires_evidence, keywords, is_active, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (cid, clean_name, clean_desc, department_id, prio, sla, 1 if requires_evidence else 0, clean_kw, now),
            )
            append_audit(conn, user.id, "CATEGORY_CREATED", "Category", cid, {"name": clean_name}, now)
            return cid
    except sqlite3.IntegrityError as exc:
        raise ServiceError("A category with that name already exists.") from exc


def create_staff_user(
    conn: sqlite3.Connection,
    actor: CurrentUser | None,
    full_name: str,
    email: str,
    role: str,
    password: str,
    phone: str | None = None,
    department_id: str | None = None,
    job_title: str | None = None,
) -> str:
    admin = require_user(actor, ["SUPER_ADMIN"])
    clean_name = validate_trimmed(full_name, 2, 100, "Full name")
    clean_email = validate_email(email)
    clean_role = validate_role(role)
    clean_pw = validate_password(password)
    clean_phone = validate_phone(phone)
    if clean_role in ("DEPT_ADMIN", "EMPLOYEE") and (not department_id or not (job_title or "").strip()):
        raise ValidationError("Department and job title are required for department staff.")
    if conn.execute("SELECT 1 FROM users WHERE email = ?", (clean_email,)).fetchone():
        raise ServiceError("An account with this email already exists.")

    uid = new_id()
    now = utc_now_iso()
    phone_enc = encrypt_text(clean_phone, context="user_phone") if clean_phone else None
    phone_mask = mask_phone(clean_phone) if clean_phone else None

    with transaction(conn):
        conn.execute(
            """
            INSERT INTO users (id, full_name, email, phone_encrypted, phone_masked, password_hash, role, is_active, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (uid, clean_name, clean_email, phone_enc, phone_mask, hash_password(clean_pw), clean_role, now, now),
        )
        if clean_role in ("DEPT_ADMIN", "EMPLOYEE"):
            conn.execute(
                """
                INSERT INTO employees (id, user_id, department_id, job_title, is_active, created_at)
                VALUES (?, ?, ?, ?, 1, ?)
                """,
                (new_id(), uid, department_id, job_title.strip(), now),
            )
        append_audit(conn, admin.id, "USER_CREATED", "User", uid, {"role": clean_role}, now)
    return uid


def update_user_account(
    conn: sqlite3.Connection,
    actor: CurrentUser | None,
    target_user_id: str,
    role: str,
    is_active: bool,
    department_id: str | None = None,
    job_title: str | None = None,
) -> None:
    admin = require_user(actor, ["SUPER_ADMIN"])
    target = conn.execute("SELECT * FROM users WHERE id = ?", (target_user_id,)).fetchone()
    if not target:
        raise ServiceError("User not found.")
    clean_role = validate_role(role)
    if target["id"] == admin.id and (clean_role != "SUPER_ADMIN" or not is_active):
        raise ServiceError("You cannot remove your own administrator access.")
    if clean_role in ("DEPT_ADMIN", "EMPLOYEE") and (not department_id or not (job_title or "").strip()):
        raise ValidationError("Department and job title are required for department staff.")

    emp = conn.execute("SELECT * FROM employees WHERE user_id = ?", (target_user_id,)).fetchone()
    now = utc_now_iso()

    with transaction(conn):
        conn.execute(
            "UPDATE users SET role = ?, is_active = ?, updated_at = ? WHERE id = ?",
            (clean_role, 1 if is_active else 0, now, target_user_id),
        )
        if clean_role in ("DEPT_ADMIN", "EMPLOYEE"):
            if emp:
                conn.execute(
                    "UPDATE employees SET department_id = ?, job_title = ?, is_active = 1 WHERE user_id = ?",
                    (department_id, job_title.strip(), target_user_id),
                )
            else:
                conn.execute(
                    "INSERT INTO employees (id, user_id, department_id, job_title, is_active, created_at) VALUES (?, ?, ?, ?, 1, ?)",
                    (new_id(), target_user_id, department_id, job_title.strip(), now),
                )
        elif emp:
            conn.execute("UPDATE employees SET is_active = 0 WHERE user_id = ?", (target_user_id,))

        if emp and (emp["department_id"] != department_id or not is_active or clean_role != "EMPLOYEE"):
            conn.execute(
                "UPDATE assignments SET unassigned_at = ? WHERE employee_id = ? AND unassigned_at IS NULL",
                (now, emp["id"]),
            )
        append_audit(
            conn,
            admin.id,
            "USER_UPDATED",
            "User",
            target_user_id,
            {"role": {"from": target["role"], "to": clean_role}, "isActive": {"from": bool(target["is_active"]), "to": is_active}},
            now,
        )


def save_settings(conn: sqlite3.Connection, actor: CurrentUser | None, updates: dict[str, int]) -> None:
    admin = require_user(actor, ["SUPER_ADMIN"])
    now = utc_now_iso()
    clean: dict[str, str] = {}
    for key in SETTING_DEFAULTS:
        if key == "overdueBasis":
            continue
        if key in updates:
            val = int(updates[key])
            if not (1 <= val <= 10000):
                raise ValidationError(f"Invalid value for {key}.")
            clean[key] = str(val)
    with transaction(conn):
        for k, v in clean.items():
            conn.execute(
                "INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
                (k, v, now),
            )
        append_audit(conn, admin.id, "SETTINGS_UPDATED", "Setting", None, clean, now)


# ---------------------------------------------------------------------------
# Queries (Scoped via RBAC) & Public Tracking & Export
# ---------------------------------------------------------------------------


def list_scoped_complaints(
    conn: sqlite3.Connection,
    user: CurrentUser,
    status: str | None = None,
    department_id: str | None = None,
    category_id: str | None = None,
    area: str | None = None,
    priority: str | None = None,
    search: str | None = None,
    only_overdue: bool = False,
) -> list[dict[str, Any]]:
    scope_sql, params = complaint_scope_sql(user, "c")
    clauses = [scope_sql]
    if status and status != "ALL":
        clauses.append("c.status = ?")
        params.append(status)
    if department_id and department_id != "ALL":
        clauses.append("c.department_id = ?")
        params.append(department_id)
    if category_id and category_id != "ALL":
        clauses.append("c.category_id = ?")
        params.append(category_id)
    if area and area != "ALL":
        clauses.append("c.area = ?")
        params.append(area)
    if priority and priority != "ALL":
        clauses.append("c.priority = ?")
        params.append(priority)
    if search and search.strip():
        q = f"%{search.strip()}%"
        clauses.append("(c.tracking_code LIKE ? OR c.title LIKE ? OR c.area LIKE ?)")
        params.extend([q, q, q])

    where_sql = " AND ".join(clauses)
    rows = conn.execute(
        f"""
        SELECT c.*, cat.name AS category_name, cat.requires_evidence,
               d.name AS department_name, u.full_name AS citizen_name
        FROM complaints c
        JOIN categories cat ON cat.id = c.category_id
        JOIN departments d ON d.id = c.department_id
        JOIN users u ON u.id = c.citizen_id
        WHERE {where_sql}
        ORDER BY c.created_at DESC
        """,
        params,
    ).fetchall()

    out = []
    for r in rows:
        d = dict(r)
        d["is_overdue"] = is_overdue(d["status"], d["due_at"])
        if only_overdue and not d["is_overdue"]:
            continue
        # Privacy: Monitor does not see citizen names; Citizen does not see internal staff names
        if user.role == "MONITOR":
            d["citizen_name"] = "Protected (Privacy Rule)"
        out.append(d)
    return out


def get_complaint_detail(conn: sqlite3.Connection, user: CurrentUser, complaint_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT c.*, cat.name AS category_name, cat.requires_evidence, cat.sla_days,
               d.name AS department_name, u.full_name AS citizen_name, u.email AS citizen_email, u.phone_masked AS citizen_phone
        FROM complaints c
        JOIN categories cat ON cat.id = c.category_id
        JOIN departments d ON d.id = c.department_id
        JOIN users u ON u.id = c.citizen_id
        WHERE c.id = ?
        """,
        (complaint_id,),
    ).fetchone()
    if not row:
        return None

    assignments = [
        dict(r)
        for r in conn.execute(
            """
            SELECT a.*, e.job_title, u.full_name AS employee_name
            FROM assignments a
            JOIN employees e ON e.id = a.employee_id
            JOIN users u ON u.id = e.user_id
            WHERE a.complaint_id = ?
            ORDER BY a.assigned_at DESC
            """,
            (complaint_id,),
        ).fetchall()
    ]
    if not can_view_complaint(user, row["citizen_id"], row["department_id"], [a["employee_id"] for a in assignments]):
        return None

    history = [
        dict(r)
        for r in conn.execute(
            """
            SELECT h.*, u.full_name AS actor_name, u.role AS actor_role
            FROM status_history h
            LEFT JOIN users u ON u.id = h.changed_by_id
            WHERE h.complaint_id = ?
            ORDER BY h.changed_at ASC
            """,
            (complaint_id,),
        ).fetchall()
    ]
    work_updates = [
        dict(r)
        for r in conn.execute(
            """
            SELECT w.*, u.full_name AS employee_name, e.job_title
            FROM work_updates w
            JOIN employees e ON e.id = w.employee_id
            JOIN users u ON u.id = e.user_id
            WHERE w.complaint_id = ?
            ORDER BY w.created_at ASC
            """,
            (complaint_id,),
        ).fetchall()
    ]
    attachments = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM complaint_attachments WHERE complaint_id = ? ORDER BY created_at ASC",
            (complaint_id,),
        ).fetchall()
    ]
    feedbacks = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM feedback WHERE complaint_id = ? ORDER BY cycle ASC",
            (complaint_id,),
        ).fetchall()
    ]
    escalations = [
        dict(r)
        for r in conn.execute(
            """
            SELECT es.*, u.full_name AS escalated_to_name
            FROM escalations es
            JOIN users u ON u.id = es.escalated_to_id
            WHERE es.complaint_id = ?
            ORDER BY es.escalated_at DESC
            """,
            (complaint_id,),
        ).fetchall()
    ]

    detail = dict(row)
    detail["is_overdue"] = is_overdue(detail["status"], detail["due_at"])
    # Privacy minimization rules:
    if user.role == "CITIZEN":
        for h in history:
            h["actor_name"] = "You" if h["changed_by_id"] == user.id else (h["actor_role"] or "Staff")
        for w in work_updates:
            w["employee_name"] = w["job_title"]
        for a in assignments:
            a["employee_name"] = a["job_title"]
    elif user.role == "MONITOR":
        detail["citizen_name"] = "Protected (Privacy Policy)"
        detail["citizen_email"] = "Protected"
        detail["citizen_phone"] = "Protected"

    detail["assignments"] = assignments
    detail["history"] = history
    detail["work_updates"] = work_updates
    detail["attachments"] = attachments
    detail["feedbacks"] = feedbacks
    detail["escalations"] = escalations
    return detail


def public_track_complaint(conn: sqlite3.Connection, raw_code: str) -> dict[str, Any] | None:
    """Anonymous public tracking: returns sanitized status & timeline with zero PII."""
    code = normalize_tracking_code(raw_code)
    if not code:
        return None
    c = conn.execute(
        """
        SELECT c.id, c.tracking_code, c.status, c.priority, c.area, c.created_at, c.due_at,
               c.resolved_at, c.closed_at, c.rejection_reason,
               cat.name AS category_name, d.name AS department_name
        FROM complaints c
        JOIN categories cat ON cat.id = c.category_id
        JOIN departments d ON d.id = c.department_id
        WHERE c.tracking_code = ?
        """,
        (code,),
    ).fetchone()
    if not c:
        return None
    history = [
        dict(r)
        for r in conn.execute(
            """
            SELECT h.old_status, h.new_status, h.changed_at, u.role AS actor_role
            FROM status_history h
            LEFT JOIN users u ON u.id = h.changed_by_id
            WHERE h.complaint_id = ?
            ORDER BY h.changed_at ASC
            """,
            (c["id"],),
        ).fetchall()
    ]
    out = dict(c)
    out["is_overdue"] = is_overdue(out["status"], out["due_at"])
    out["history"] = history
    return out


def export_sanitized_csv(conn: sqlite3.Connection, user: CurrentUser) -> str:
    """Exports scoped complaints CSV stripped of all citizen/staff PII."""
    require_user(user, ["SUPER_ADMIN", "DEPT_ADMIN", "MONITOR"])
    rows = list_scoped_complaints(conn, user)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["TrackingCode", "Department", "Category", "Area", "Priority", "Status", "Overdue", "CreatedAt", "DueAt", "ClosedAt"]
    )
    for r in rows:
        writer.writerow(
            [
                r["tracking_code"],
                r["department_name"],
                r["category_name"],
                r["area"],
                r["priority"],
                r["status"],
                "Yes" if r["is_overdue"] else "No",
                r["created_at"][:10],
                (r["due_at"] or "")[:10],
                (r["closed_at"] or "")[:10],
            ]
        )
    return buf.getvalue()
