"""Role-Based Access Control (RBAC) & Record-Level Scoping (IDOR Prevention)."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Iterable


class AuthorizationError(PermissionError):
    """Raised when an unauthenticated or unauthorized user attempts an action."""


@dataclass(frozen=True)
class CurrentUser:
    id: str
    full_name: str
    email: str
    phone_masked: str | None
    role: str
    department_id: str | None
    department_name: str | None
    employee_id: str | None


def load_user_by_id(conn: sqlite3.Connection, user_id: str) -> CurrentUser | None:
    """Re-reads role, active status, and department profile from DB on every request."""
    row = conn.execute(
        """
        SELECT u.id, u.full_name, u.email, u.phone_masked, u.role, u.is_active,
               e.id AS emp_id, e.department_id AS emp_dept_id, e.is_active AS emp_active,
               d.name AS dept_name
        FROM users u
        LEFT JOIN employees e ON e.user_id = u.id
        LEFT JOIN departments d ON d.id = e.department_id
        WHERE u.id = ?
        """,
        (user_id,),
    ).fetchone()
    if not row or not row["is_active"]:
        return None
    emp_active = bool(row["emp_active"]) if row["emp_id"] else False
    return CurrentUser(
        id=row["id"],
        full_name=row["full_name"],
        email=row["email"],
        phone_masked=row["phone_masked"],
        role=row["role"],
        department_id=row["emp_dept_id"] if emp_active else None,
        department_name=row["dept_name"] if emp_active else None,
        employee_id=row["emp_id"] if emp_active else None,
    )


def require_user(user: CurrentUser | None, roles: Iterable[str] | None = None) -> CurrentUser:
    """Enforces server-side authentication and role authorization."""
    if user is None:
        raise AuthorizationError("Authentication required. Please sign in.")
    if roles is not None and user.role not in set(roles):
        raise AuthorizationError("Access forbidden for your current role.")
    return user


def complaint_scope_sql(user: CurrentUser, alias: str = "c") -> tuple[str, list]:
    """Returns parameterized SQL WHERE clause scoping complaint rows to `user`."""
    if user.role == "CITIZEN":
        return f"{alias}.citizen_id = ?", [user.id]
    if user.role == "DEPT_ADMIN":
        return f"{alias}.department_id = ?", [user.department_id or "__none__"]
    if user.role == "EMPLOYEE":
        return (
            f"EXISTS (SELECT 1 FROM assignments a WHERE a.complaint_id = {alias}.id AND a.employee_id = ?)",
            [user.employee_id or "__none__"],
        )
    if user.role in ("SUPER_ADMIN", "MONITOR"):
        return "1 = 1", []
    return "1 = 0", []


def can_view_complaint(
    user: CurrentUser,
    complaint_citizen_id: str,
    complaint_department_id: str,
    assigned_employee_ids: Iterable[str],
) -> bool:
    """Record-level access check preventing IDOR (Insecure Direct Object Reference)."""
    if user.role == "CITIZEN":
        return complaint_citizen_id == user.id
    if user.role == "DEPT_ADMIN":
        return bool(user.department_id and complaint_department_id == user.department_id)
    if user.role == "EMPLOYEE":
        return bool(user.employee_id and user.employee_id in set(assigned_employee_ids))
    if user.role in ("SUPER_ADMIN", "MONITOR"):
        return True
    return False


def can_manage_department(user: CurrentUser, department_id: str) -> bool:
    """True if user can review/assign/verify complaints of `department_id`."""
    if user.role == "SUPER_ADMIN":
        return True
    return user.role == "DEPT_ADMIN" and user.department_id == department_id
