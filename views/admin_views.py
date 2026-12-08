"""Super Admin & Monitor administration views: users, departments, categories, settings, audit."""

from __future__ import annotations

import sqlite3

import pandas as pd
import streamlit as st

from civicconnect.constants import PRIORITIES, ROLES, SETTING_DEFAULTS
from civicconnect.rbac import AuthorizationError, CurrentUser
from civicconnect.services import (
    ServiceError,
    create_staff_user,
    save_category,
    save_department,
    save_settings,
    toggle_department,
    update_user_account,
)
from civicconnect.validation import ValidationError
from views.styles import page_header, section_header


def render_admin_panel(conn: sqlite3.Connection, user: CurrentUser) -> None:
    page_header(
        "Administration & Routing Configuration",
        "Manage RBAC user accounts, municipal departments, SLA category routing, and system thresholds.",
        kicker="System Administration",
    )
    tab_users, tab_depts, tab_cats, tab_settings = st.tabs(
        ["Users & RBAC", "Departments", "Categories & SLA Routing", "System Settings"]
    )

    depts = [dict(r) for r in conn.execute("SELECT * FROM departments ORDER BY name ASC").fetchall()]
    active_depts = [d for d in depts if d["is_active"]]

    with tab_users:
        with st.container(border=True):
            section_header("Registered RBAC Accounts", "Phone numbers are stored encrypted and displayed masked.")
            users = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT u.id, u.full_name, u.email, u.phone_masked, u.role, u.is_active,
                           e.department_id, e.job_title, d.name AS dept_name
                    FROM users u
                    LEFT JOIN employees e ON e.user_id = u.id
                    LEFT JOIN departments d ON d.id = e.department_id
                    ORDER BY u.role ASC, u.full_name ASC
                    """
                ).fetchall()
            ]
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Name": u["full_name"],
                            "Email": u["email"],
                            "Phone (Masked)": u["phone_masked"] or "—",
                            "Role": u["role"],
                            "Department": u["dept_name"] or "—",
                            "Active": "Yes" if u["is_active"] else "No",
                        }
                        for u in users
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )

        col_create, col_edit = st.columns(2, gap="large")
        with col_create:
            with st.form("create_user_form"):
                section_header("Create Staff / User Account", "Department and job title are required for staff roles.")
                fn = st.text_input("Full Name")
                em = st.text_input("Email")
                ph = st.text_input("Phone (optional)")
                rl = st.selectbox("Role", ROLES)
                dp = st.selectbox(
                    "Department (for DEPT_ADMIN / EMPLOYEE)",
                    ["", *[d["id"] for d in active_depts]],
                    format_func=lambda x: "— None —" if not x else next(d["name"] for d in active_depts if d["id"] == x),
                )
                jt = st.text_input("Job Title (for staff)")
                pw = st.text_input("Initial Password", type="password", value="Password123!")
                if st.form_submit_button("Create User", type="primary", use_container_width=True):
                    try:
                        create_staff_user(conn, user, fn, em, rl, pw, ph, dp or None, jt or None)
                        st.success("User created and audit-logged.")
                        st.rerun()
                    except (ServiceError, ValidationError, AuthorizationError) as exc:
                        st.error(str(exc))

        with col_edit:
            with st.container(border=True):
                section_header("Update User Role / Active Status", "Changes take effect immediately via per-request DB verification.")
                u_map = {u["id"]: f"{u['full_name']} ({u['email']} · {u['role']})" for u in users}
                sel_uid = st.selectbox("Select User", list(u_map.keys()), format_func=lambda k: u_map[k])
                target = next(u for u in users if u["id"] == sel_uid)
                with st.form("edit_user_form"):
                    new_role = st.selectbox("Role", ROLES, index=ROLES.index(target["role"]))
                    new_active = st.checkbox("Account Active", value=bool(target["is_active"]))
                    dept_ids = ["", *[d["id"] for d in active_depts]]
                    cur_dept_idx = dept_ids.index(target["department_id"]) if target["department_id"] in dept_ids else 0
                    new_dept = st.selectbox(
                        "Department",
                        dept_ids,
                        index=cur_dept_idx,
                        format_func=lambda x: "— None —" if not x else next(d["name"] for d in active_depts if d["id"] == x),
                    )
                    new_title = st.text_input("Job Title", value=target["job_title"] or "")
                    if st.form_submit_button("Save User Changes", type="primary", use_container_width=True):
                        try:
                            update_user_account(conn, user, sel_uid, new_role, new_active, new_dept or None, new_title or None)
                            st.success("User updated.")
                            st.rerun()
                        except (ServiceError, ValidationError, AuthorizationError) as exc:
                            st.error(str(exc))

    with tab_depts:
        with st.container(border=True):
            section_header("Municipal Departments", "Soft deactivation preserves historical complaints and audit references.")
            st.dataframe(pd.DataFrame(depts)[["name", "description", "contact_details", "is_active"]], use_container_width=True, hide_index=True)

        col_add, col_tog = st.columns(2, gap="large")
        with col_add:
            with st.form("add_dept_form"):
                section_header("Add Department")
                d_name = st.text_input("New Department Name")
                d_desc = st.text_input("Description")
                d_cont = st.text_input("Contact Details")
                if st.form_submit_button("Add Department", type="primary", use_container_width=True):
                    try:
                        save_department(conn, user, d_name, d_desc, d_cont)
                        st.success("Department created.")
                        st.rerun()
                    except (ServiceError, ValidationError) as exc:
                        st.error(str(exc))
        with col_tog:
            with st.container(border=True):
                section_header("Department Status Control", "Re-map active categories before deactivating a department.")
                if depts:
                    sel_d = st.selectbox("Toggle Department Active State", depts, format_func=lambda d: f"{d['name']} ({'Active' if d['is_active'] else 'Inactive'})")
                    if st.button("Activate / Deactivate Department", use_container_width=True):
                        try:
                            toggle_department(conn, user, sel_d["id"])
                            st.rerun()
                        except ServiceError as exc:
                            st.error(str(exc))

    with tab_cats:
        with st.container(border=True):
            section_header("Categories & Automated Routing Rules", "Complaints inherit department routing and SLA days at submission.")
            cats = [
                dict(r)
                for r in conn.execute(
                    "SELECT c.*, d.name AS dept_name FROM categories c JOIN departments d ON d.id = c.department_id ORDER BY c.name ASC"
                ).fetchall()
            ]
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Category": c["name"],
                            "Routed Department": c["dept_name"],
                            "Priority": c["default_priority"],
                            "SLA (Days)": c["sla_days"],
                            "Requires Evidence": bool(c["requires_evidence"]),
                            "Active": bool(c["is_active"]),
                        }
                        for c in cats
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )

        with st.form("add_cat_form"):
            section_header("Add Category & Routing Rule")
            c_name = st.text_input("Category Name")
            c_dept = st.selectbox("Target Department", active_depts, format_func=lambda d: d["name"])
            col1, col2, col3 = st.columns(3)
            c_prio = col1.selectbox("Default Priority", PRIORITIES, index=1)
            c_sla = col2.number_input("SLA Days", min_value=1, max_value=365, value=7)
            c_ev = col3.checkbox("Requires Resolution Photo Evidence")
            c_kw = st.text_input("AI Suggester Keywords (comma-separated)")
            if st.form_submit_button("Save Category", type="primary"):
                try:
                    save_category(conn, user, c_name, c_dept["id"], c_prio, int(c_sla), c_ev, c_kw)
                    st.success("Category saved.")
                    st.rerun()
                except (ServiceError, ValidationError) as exc:
                    st.error(str(exc))

    with tab_settings:
        cur_settings = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM settings").fetchall()}
        with st.form("settings_form"):
            section_header("System Thresholds & Policy Settings", "All configuration changes are written to the hash-chained audit log.")
            s1, s2 = st.columns(2)
            rw = s1.number_input("Reopen Window (days)", min_value=1, max_value=365, value=int(cur_settings.get("reopenWindowDays", SETTING_DEFAULTS["reopenWindowDays"])))
            dr = s2.number_input("Duplicate Detection Radius (meters)", min_value=10, max_value=10000, value=int(cur_settings.get("duplicateRadiusMeters", SETTING_DEFAULTS["duplicateRadiusMeters"])))
            dw = s1.number_input("Duplicate Time Window (days)", min_value=1, max_value=365, value=int(cur_settings.get("duplicateWindowDays", SETTING_DEFAULTS["duplicateWindowDays"])))
            mu = s2.number_input("Max Photo Upload Size (MB)", min_value=1, max_value=50, value=int(cur_settings.get("maxUploadMB", SETTING_DEFAULTS["maxUploadMB"])))
            if st.form_submit_button("Save System Settings", type="primary"):
                try:
                    save_settings(conn, user, {"reopenWindowDays": rw, "duplicateRadiusMeters": dr, "duplicateWindowDays": dw, "maxUploadMB": mu})
                    st.success("Settings saved and audit-logged.")
                    st.rerun()
                except (ServiceError, ValidationError) as exc:
                    st.error(str(exc))


def render_audit_log(conn: sqlite3.Connection) -> None:
    page_header(
        "Immutable Audit Trail",
        "Chronological security and workflow event log secured by SHA-256 hash chaining.",
        kicker="Compliance & Forensics",
    )

    with st.container(border=True):
        section_header("Filter Audit Events")
        col1, col2 = st.columns([2.2, 1])
        action_filter = col1.text_input("Filter by Action (e.g. LOGIN, STATUS_CHANGE, SLA_ESCALATION)")
        limit = col2.selectbox("Rows to display", [50, 150, 500], index=0)

    sql = """
        SELECT a.seq, a.created_at, a.action, a.entity_type, a.entity_id, a.details,
               a.entry_hash, u.email AS actor_email, u.role AS actor_role
        FROM audit_logs a
        LEFT JOIN users u ON u.id = a.actor_user_id
    """
    params = []
    if action_filter.strip():
        sql += " WHERE a.action LIKE ?"
        params.append(f"%{action_filter.strip().upper()}%")
    sql += " ORDER BY a.seq DESC LIMIT ?"
    params.append(limit)

    rows = conn.execute(sql, params).fetchall()
    with st.container(border=True):
        section_header(f"Audit Entries ({len(rows)})", "Each entry includes a cryptographic SHA-256 digest linking to the previous sequence record.")
        df = pd.DataFrame(
            [
                {
                    "Seq": r["seq"],
                    "Timestamp": r["created_at"][:19].replace("T", " "),
                    "Actor": r["actor_email"] or "System",
                    "Role": r["actor_role"] or "SYSTEM",
                    "Action": r["action"],
                    "Entity": f"{r['entity_type']}:{r['entity_id'] or ''}",
                    "Details": r["details"] or "",
                    "SHA-256 Entry Hash": r["entry_hash"][:16] + "…",
                }
                for r in rows
            ]
        )
        st.dataframe(df, use_container_width=True, hide_index=True)
