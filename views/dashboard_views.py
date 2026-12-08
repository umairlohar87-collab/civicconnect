"""Role-specific dashboards, notifications, and profile management."""

from __future__ import annotations

import html
import sqlite3

import pandas as pd
import streamlit as st

from civicconnect.audit import verify_database_audit_chain
from civicconnect.constants import OPEN_STATUSES, ROLE_LABELS, STATUS_SHORT
from civicconnect.rbac import CurrentUser
from civicconnect.reports import compute_report, department_comparison
from civicconnect.security import decrypt_text
from civicconnect.services import ServiceError, change_password, list_scoped_complaints, update_profile
from civicconnect.sla import run_sla_check
from civicconnect.validation import ValidationError
from views.styles import kpi_card, page_header, section_header


def render_dashboard(conn: sqlite3.Connection, user: CurrentUser) -> None:
    dept_sub = f" · {user.department_name}" if user.department_name else ""
    page_header(
        f"{ROLE_LABELS[user.role]} Dashboard",
        f"Welcome back, {user.full_name} ({user.email}){dept_sub}",
        kicker=f"{ROLE_LABELS[user.role]} Workspace",
    )

    if user.role in ("SUPER_ADMIN", "DEPT_ADMIN", "MONITOR"):
        auto_esc = run_sla_check(conn, actor_user_id=None)
        if auto_esc > 0:
            st.toast(f"SLA sweep escalated {auto_esc} overdue complaint(s).")

    scoped = list_scoped_complaints(conn, user)
    open_cnt = sum(1 for c in scoped if c["status"] in OPEN_STATUSES)
    overdue_cnt = sum(1 for c in scoped if c["is_overdue"])
    closed_cnt = sum(1 for c in scoped if c["status"] == "CLOSED")

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        kpi_card("Scoped Complaints", len(scoped), icon="📋", accent="#2563EB", tint="#EFF6FF", subtext="Accessible in your role scope")
    with c2:
        kpi_card("Open / Active", open_cnt, icon="⚡", accent="#4F46E5", tint="#EEF2FF", subtext="Awaiting completion")
    with c3:
        kpi_card(
            "Overdue (SLA)",
            overdue_cnt,
            icon="⚠",
            accent="#DC2626" if overdue_cnt > 0 else "#059669",
            tint="#FEF2F2" if overdue_cnt > 0 else "#ECFDF5",
            subtext="Past target due date",
        )
    with c4:
        kpi_card("Closed / Verified", closed_cnt, icon="✓", accent="#059669", tint="#ECFDF5", subtext="Verified outcomes")

    if user.role == "CITIZEN":
        needs_info = [c for c in scoped if c["status"] == "NEEDS_INFO"]
        if needs_info:
            st.warning(f"{len(needs_info)} complaint(s) need additional information from you. Open **Complaints** to respond.")
        with st.container(border=True):
            section_header("Quick Actions", "Submit a new municipal issue or inspect the timeline of your existing complaints.")
            col1, col2, col3 = st.columns(3)
            if col1.button("Submit a New Complaint", type="primary", use_container_width=True, key="dash_cit_submit"):
                st.session_state["nav_page"] = "Submit Complaint"
                st.rerun()
            if col2.button("View My Complaints", use_container_width=True, key="dash_cit_complaints"):
                st.session_state["nav_page"] = "Complaints"
                st.rerun()
            if col3.button("Check Notifications", use_container_width=True, key="dash_cit_notif"):
                st.session_state["nav_page"] = "Notifications"
                st.rerun()

    elif user.role == "DEPT_ADMIN":
        review_q = sum(1 for c in scoped if c["status"] in ("SUBMITTED", "UNDER_REVIEW", "REOPENED"))
        verify_q = sum(1 for c in scoped if c["status"] == "RESOLVED")
        with st.container(border=True):
            section_header("Department Queue & SLA Operations", "Monitor intake review, verification backlog, and navigate to department queues.")
            col1, col2, col3, col4 = st.columns([1, 1, 1, 1], vertical_alignment="center")
            with col1:
                kpi_card("Review / Assign Queue", review_q, icon="📥", accent="#2563EB", tint="#EFF6FF")
            with col2:
                kpi_card("Awaiting Verification", verify_q, icon="🔍", accent="#0F766E", tint="#F0FDFA")
            with col3:
                if st.button("Open Complaints Queue", type="primary", use_container_width=True, key="dash_da_cmp"):
                    st.session_state["nav_page"] = "Complaints"
                    st.rerun()
                if st.button("View Analytics & Map", use_container_width=True, key="dash_da_ana"):
                    st.session_state["nav_page"] = "Analytics & Map"
                    st.rerun()
            with col4:
                if st.button("Run SLA Escalation Check", use_container_width=True, key="dash_da_sla"):
                    n = run_sla_check(conn, actor_user_id=user.id)
                    st.success(f"SLA check complete: {n} new escalation(s) created.")

    elif user.role == "EMPLOYEE":
        assigned_q = sum(1 for c in scoped if c["status"] == "ASSIGNED")
        prog_q = sum(1 for c in scoped if c["status"] == "IN_PROGRESS")
        col1, col2 = st.columns(2)
        with col1:
            kpi_card("Pending Acceptance", assigned_q, icon="📌", accent="#4F46E5", tint="#EEF2FF", subtext="Ready to accept & start")
        with col2:
            kpi_card("Work In Progress", prog_q, icon="🛠", accent="#7C3AED", tint="#F5F3FF", subtext="Active field execution")
        with st.container(border=True):
            section_header("Field Workspace Actions", "Open your assigned task queue to post progress updates or upload resolution proof.")
            e1, e2 = st.columns(2)
            if e1.button("Open My Assigned Tasks", type="primary", use_container_width=True, key="dash_emp_tasks"):
                st.session_state["nav_page"] = "Complaints"
                st.rerun()
            if e2.button("View Notifications", use_container_width=True, key="dash_emp_notif"):
                st.session_state["nav_page"] = "Notifications"
                st.rerun()

    elif user.role == "MONITOR":
        with st.container(border=True):
            section_header("Monitoring Shortcuts", "Inspect cross-department analytics, immutable audit logs, or security integrity.")
            m1, m2, m3 = st.columns(3)
            if m1.button("Open Analytics & Map", type="primary", use_container_width=True, key="dash_mon_ana"):
                st.session_state["nav_page"] = "Analytics & Map"
                st.rerun()
            if m2.button("Inspect Audit Trail", use_container_width=True, key="dash_mon_aud"):
                st.session_state["nav_page"] = "Audit Trail"
                st.rerun()
            if m3.button("Open Security Center", use_container_width=True, key="dash_mon_sec"):
                st.session_state["nav_page"] = "Security Center"
                st.rerun()

        with st.container(border=True):
            section_header("Department Service Comparison", "System-wide SLA, closure, and rating performance across departments.")
            comp = department_comparison(conn)
            if comp:
                st.dataframe(pd.DataFrame(comp).drop(columns=["id"]), use_container_width=True, hide_index=True)

    elif user.role == "SUPER_ADMIN":
        chain_ok, chain_len, err = verify_database_audit_chain(conn)
        if chain_ok:
            st.success(f"SHA-256 Audit Log Hash Chain Verified ({chain_len} immutable entries).")
        else:
            st.error(f"Audit chain alert: {err}")
        rep = compute_report(conn, user)
        rate_str = f"{rep['resolution_rate'] * 100:.1f}%" if rep["resolution_rate"] is not None else "—"
        avg_str = f"{rep['avg_close_days']:.1f} days" if rep["avg_close_days"] is not None else "—"
        rating_str = f"{rep['avg_rating']:.2f} / 5" if rep["avg_rating"] is not None else "—"
        s1, s2, s3 = st.columns(3)
        with s1:
            kpi_card("Resolution Rate", rate_str, icon="📈", accent="#059669", tint="#ECFDF5", subtext="(Resolved + Closed) ÷ (Total − Rejected)")
        with s2:
            kpi_card("Avg Time to Close", avg_str, icon="⏱", accent="#2563EB", tint="#EFF6FF", subtext="Mean time from submission to closure")
        with s3:
            kpi_card("Citizen Satisfaction", rating_str, icon="★", accent="#D97706", tint="#FFFBEB", subtext="Post-closure citizen ratings")

        with st.container(border=True):
            section_header("Administration & Oversight Shortcuts", "Jump directly to complaints, analytics, RBAC admin, or security verification.")
            a1, a2, a3, a4 = st.columns(4)
            if a1.button("Manage Complaints", type="primary", use_container_width=True, key="dash_sa_cmp"):
                st.session_state["nav_page"] = "Complaints"
                st.rerun()
            if a2.button("Analytics & Map", use_container_width=True, key="dash_sa_ana"):
                st.session_state["nav_page"] = "Analytics & Map"
                st.rerun()
            if a3.button("Security Center", use_container_width=True, key="dash_sa_sec"):
                st.session_state["nav_page"] = "Security Center"
                st.rerun()
            if a4.button("Admin Panel", use_container_width=True, key="dash_sa_adm"):
                st.session_state["nav_page"] = "Admin Panel"
                st.rerun()

    with st.container(border=True):
        section_header("Recent Scoped Complaints", "Latest records visible under your role authorization policy.")
        if not scoped:
            st.info("No complaints found in your scope.")
        else:
            df = pd.DataFrame(
                [
                    {
                        "Tracking Code": c["tracking_code"],
                        "Title": c["title"],
                        "Category": c["category_name"],
                        "Area": c["area"],
                        "Priority": c["priority"],
                        "Status": STATUS_SHORT.get(c["status"], c["status"]),
                        "Overdue": "Yes" if c["is_overdue"] else "No",
                        "Created": c["created_at"][:10],
                    }
                    for c in scoped[:12]
                ]
            )
            st.dataframe(df, use_container_width=True, hide_index=True)


def render_notifications(conn: sqlite3.Connection, user: CurrentUser) -> None:
    page_header("Notifications", "Workflow updates and automated SLA escalation alerts for your account.", kicker="Inbox")

    top_l, top_r = st.columns([3, 1], vertical_alignment="center")
    with top_l:
        st.caption("Showing your latest 50 notifications.")
    with top_r:
        if st.button("Mark All as Read", type="secondary", use_container_width=True):
            conn.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (user.id,))
            conn.commit()
            st.rerun()

    rows = conn.execute(
        "SELECT * FROM notifications WHERE user_id = ? ORDER BY created_at DESC LIMIT 50",
        (user.id,),
    ).fetchall()
    if not rows:
        st.info("No notifications yet.")
        return

    for r in rows:
        unread = not r["is_read"]
        border_col = "#2563EB" if unread else "#CBD5E1"
        bg_col = "#EFF6FF" if unread else "#FFFFFF"
        pill = (
            '<span class="cc-badge" style="background:#DBEAFE;color:#1E3A8A;border-color:#93C5FD;">NEW</span>'
            if unread
            else '<span class="cc-badge" style="background:#F1F5F9;color:#64748B;border-color:#E2E8F0;">READ</span>'
        )
        st.markdown(
            f"""
            <div style="background:{bg_col};border:1px solid #E2E8F0;border-left:4px solid {border_col};border-radius:11px;padding:0.85rem 1.1rem;margin-bottom:0.6rem;">
                <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;">
                    <div>{pill}<strong style="color:#0F172A;font-size:0.94rem;">{html.escape(r['title'])}</strong></div>
                    <span style="font-size:0.76rem;color:#64748B;"><code>{html.escape(r['event_type'])}</code> · {html.escape(r['created_at'][:16].replace('T', ' '))} UTC</span>
                </div>
                <div style="margin-top:0.35rem;font-size:0.87rem;color:#334155;">{html.escape(r['message'])}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_profile(conn: sqlite3.Connection, user: CurrentUser) -> None:
    page_header(
        "My Profile & Account Security",
        "Manage contact information (encrypted with AES-256-GCM at rest) and update your password.",
        kicker="Account Settings",
    )
    row = conn.execute("SELECT phone_encrypted, phone_masked FROM users WHERE id = ?", (user.id,)).fetchone()
    decrypted_phone = decrypt_text(row["phone_encrypted"], "user_phone") if row and row["phone_encrypted"] else ""

    col1, col2 = st.columns(2, gap="large")
    with col1:
        with st.form("profile_form"):
            section_header("Profile Details", "Your phone number is encrypted using AES-256-GCM before storage.")
            full_name = st.text_input("Full Name", value=user.full_name)
            phone = st.text_input("Phone (stored encrypted with AES-256-GCM)", value=decrypted_phone or "")
            st.text_input("Assigned Role", value=ROLE_LABELS[user.role], disabled=True)
            if st.form_submit_button("Update Profile", type="primary", use_container_width=True):
                try:
                    update_profile(conn, user, full_name, phone)
                    st.success("Profile updated.")
                    st.rerun()
                except (ServiceError, ValidationError) as exc:
                    st.error(str(exc))

    with col2:
        with st.form("password_form"):
            section_header("Change Password", "Requires current password verification; all changes are audit-logged.")
            cur_pw = st.text_input("Current Password", type="password")
            st.caption("New password: min 8 chars, at least 1 letter and 1 number.")
            new_pw = st.text_input("New Password", type="password")
            conf_pw = st.text_input("Confirm New Password", type="password")
            if st.form_submit_button("Update Password", type="primary", use_container_width=True):
                try:
                    change_password(conn, user, cur_pw, new_pw, conf_pw)
                    st.success("Password changed and audit-logged.")
                except (ServiceError, ValidationError) as exc:
                    st.error(str(exc))
