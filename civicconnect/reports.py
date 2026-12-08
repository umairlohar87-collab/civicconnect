"""MIS / DSS reporting metrics with explicit mathematical definitions."""

from __future__ import annotations

import sqlite3
from collections import Counter
from datetime import datetime, timezone
from typing import Any

from .constants import OPEN_STATUSES, STATUSES, STATUS_SHORT
from .rbac import CurrentUser, complaint_scope_sql
from .sla import is_overdue, parse_iso


def compute_report(
    conn: sqlite3.Connection,
    user: CurrentUser,
    date_from: str | None = None,
    date_to: str | None = None,
    department_id: str | None = None,
    category_id: str | None = None,
    area: str | None = None,
) -> dict[str, Any]:
    """Computes MIS KPIs, breakdowns, monthly trend, employee workload, and map points."""
    scope_sql, params = complaint_scope_sql(user, "c")
    clauses = [scope_sql]
    if department_id and department_id != "ALL":
        clauses.append("c.department_id = ?")
        params.append(department_id)
    if category_id and category_id != "ALL":
        clauses.append("c.category_id = ?")
        params.append(category_id)
    if area and area != "ALL":
        clauses.append("c.area = ?")
        params.append(area)
    if date_from:
        clauses.append("c.created_at >= ?")
        params.append(f"{date_from}T00:00:00")
    if date_to:
        clauses.append("c.created_at <= ?")
        params.append(f"{date_to}T23:59:59Z")

    where_sql = " AND ".join(clauses)
    rows = [
        dict(r)
        for r in conn.execute(
            f"""
            SELECT c.id, c.tracking_code, c.title, c.status, c.priority, c.area,
                   c.created_at, c.closed_at, c.due_at, c.latitude, c.longitude,
                   cat.name AS category_name, d.name AS department_name
            FROM complaints c
            JOIN categories cat ON cat.id = c.category_id
            JOIN departments d ON d.id = c.department_id
            WHERE {where_sql}
            ORDER BY c.created_at ASC
            """,
            params,
        ).fetchall()
    ]

    now = datetime.now(timezone.utc)
    total = len(rows)
    rejected = sum(1 for r in rows if r["status"] == "REJECTED")
    resolved = sum(1 for r in rows if r["status"] in ("RESOLVED", "CLOSED"))
    closed = [r for r in rows if r["status"] == "CLOSED" and r["closed_at"]]
    open_count = sum(1 for r in rows if r["status"] in OPEN_STATUSES)
    overdue_count = sum(1 for r in rows if is_overdue(r["status"], r["due_at"], now))
    denominator = total - rejected
    resolution_rate = (resolved / denominator) if denominator > 0 else None

    close_days: list[float] = []
    for r in closed:
        c_at = parse_iso(r["created_at"])
        cl_at = parse_iso(r["closed_at"])
        if c_at and cl_at:
            close_days.append((cl_at - c_at).total_seconds() / 86400.0)
    avg_close_days = (sum(close_days) / len(close_days)) if close_days else None

    fb = conn.execute(
        f"""
        SELECT AVG(f.rating) AS avg_rating, COUNT(f.id) AS cnt
        FROM feedback f
        JOIN complaints c ON c.id = f.complaint_id
        WHERE {where_sql}
        """,
        params,
    ).fetchone()

    by_status = [{"status": s, "name": STATUS_SHORT[s], "value": sum(1 for r in rows if r["status"] == s)} for s in STATUSES]
    by_category = [{"name": k, "value": v} for k, v in Counter(r["category_name"] for r in rows).most_common()]
    by_department = [{"name": k, "value": v} for k, v in Counter(r["department_name"] for r in rows).most_common()]
    by_area = [{"name": k, "value": v} for k, v in Counter(r["area"] for r in rows).most_common()]
    by_priority = [{"name": k, "value": v} for k, v in Counter(r["priority"] for r in rows).most_common()]

    # Monthly trend
    received_by_month: Counter[str] = Counter()
    closed_by_month: Counter[str] = Counter()
    for r in rows:
        received_by_month[r["created_at"][:7]] += 1
        if r["closed_at"]:
            closed_by_month[r["closed_at"][:7]] += 1
    all_months = sorted(set(received_by_month.keys()) | set(closed_by_month.keys()))
    trend = [
        {"month": m, "received": received_by_month[m], "closed": closed_by_month[m]}
        for m in all_months
    ]

    points = [
        {
            "id": r["id"],
            "tracking_code": r["tracking_code"],
            "title": r["title"],
            "lat": r["latitude"],
            "lon": r["longitude"],
            "status": r["status"],
            "category": r["category_name"],
            "area": r["area"],
            "overdue": is_overdue(r["status"], r["due_at"], now),
        }
        for r in rows
        if r["latitude"] is not None and r["longitude"] is not None
    ]

    return {
        "total": total,
        "open": open_count,
        "resolved": resolved,
        "closed_count": len(closed),
        "rejected": rejected,
        "overdue": overdue_count,
        "resolution_rate": resolution_rate,
        "resolution_denominator": denominator,
        "avg_close_days": avg_close_days,
        "avg_rating": fb["avg_rating"] if fb else None,
        "rating_count": fb["cnt"] if fb else 0,
        "by_status": by_status,
        "by_category": by_category,
        "by_department": by_department,
        "by_area": by_area,
        "by_priority": by_priority,
        "trend": trend,
        "points": points,
    }


def department_comparison(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Cross-department performance & workload metrics."""
    now = datetime.now(timezone.utc)
    depts = conn.execute("SELECT id, name FROM departments WHERE is_active = 1 ORDER BY name ASC").fetchall()
    out = []
    for d in depts:
        rows = conn.execute(
            "SELECT id, status, created_at, closed_at, due_at FROM complaints WHERE department_id = ?",
            (d["id"],),
        ).fetchall()
        closed = [r for r in rows if r["status"] == "CLOSED" and r["closed_at"]]
        ratings = [
            r["rating"]
            for r in conn.execute(
                """
                SELECT f.rating FROM feedback f
                JOIN complaints c ON c.id = f.complaint_id
                WHERE c.department_id = ?
                """,
                (d["id"],),
            ).fetchall()
        ]
        staff_row = conn.execute(
            """
            SELECT COUNT(*) AS cnt FROM employees e
            JOIN users u ON u.id = e.user_id
            WHERE e.department_id = ? AND e.is_active = 1 AND u.role = 'EMPLOYEE' AND u.is_active = 1
            """,
            (d["id"],),
        ).fetchone()
        staff = staff_row["cnt"] if staff_row else 0
        close_days = []
        for r in closed:
            c_at, cl_at = parse_iso(r["created_at"]), parse_iso(r["closed_at"])
            if c_at and cl_at:
                close_days.append((cl_at - c_at).total_seconds() / 86400.0)
        out.append(
            {
                "id": d["id"],
                "Department": d["name"],
                "Received": len(rows),
                "Open": sum(1 for r in rows if r["status"] in OPEN_STATUSES),
                "Closed": len(closed),
                "Overdue": sum(1 for r in rows if is_overdue(r["status"], r["due_at"], now)),
                "Avg Close (Days)": round(sum(close_days) / len(close_days), 1) if close_days else None,
                "Avg Rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
                "Field Staff": staff,
                "Complaints / Staff": round(len(rows) / staff, 1) if staff else None,
            }
        )
    return out


def employee_workload(conn: sqlite3.Connection, department_id: str | None = None) -> list[dict[str, Any]]:
    """Active & completed task counts per field employee."""
    clauses = ["e.is_active = 1", "u.is_active = 1", "u.role = 'EMPLOYEE'"]
    params: list[Any] = []
    if department_id and department_id != "ALL":
        clauses.append("e.department_id = ?")
        params.append(department_id)
    rows = conn.execute(
        f"""
        SELECT e.id, u.full_name, d.name AS dept_name,
               SUM(CASE WHEN a.unassigned_at IS NULL AND c.status IN ('ASSIGNED', 'IN_PROGRESS', 'RESOLVED') THEN 1 ELSE 0 END) AS active_tasks,
               SUM(CASE WHEN c.status = 'CLOSED' THEN 1 ELSE 0 END) AS completed_tasks
        FROM employees e
        JOIN users u ON u.id = e.user_id
        JOIN departments d ON d.id = e.department_id
        LEFT JOIN assignments a ON a.employee_id = e.id
        LEFT JOIN complaints c ON c.id = a.complaint_id
        WHERE {' AND '.join(clauses)}
        GROUP BY e.id, u.full_name, d.name
        ORDER BY active_tasks DESC, completed_tasks DESC
        """,
        params,
    ).fetchall()
    return [dict(r) for r in rows]
