"""CivicConnect — Python & Streamlit Entry Point.

Run with:
    python -m streamlit run app.py
"""

from __future__ import annotations

import html
import streamlit as st

from civicconnect.constants import ROLE_LABELS
from civicconnect.db import DB_PATH, get_connection, init_db, is_db_seeded
from civicconnect.rbac import load_user_by_id
from civicconnect.security import verify_session_token
from civicconnect.seed import seed_database
from views.admin_views import render_admin_panel, render_audit_log
from views.complaint_views import render_complaints, render_submit_complaint
from views.dashboard_views import render_dashboard, render_notifications, render_profile
from views.public_views import (
    render_landing,
    render_login,
    render_password_reset,
    render_public_track,
    render_register,
)
from views.reports_views import render_analytics
from views.security_lab_views import render_security_center
from views.styles import inject_css

st.set_page_config(
    page_title="CivicConnect — Citizen Complaint & Public Service Portal",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _ensure_ready() -> None:
    if not st.session_state.get("_db_initialized"):
        init_db(DB_PATH)
        if not is_db_seeded(DB_PATH):
            seed_database(DB_PATH, complaint_count=120)
        st.session_state["_db_initialized"] = True


def main() -> None:
    inject_css()
    _ensure_ready()

    conn = get_connection(DB_PATH)
    try:
        token = st.session_state.get("session_token")
        user_id = verify_session_token(token) if token else None
        user = load_user_by_id(conn, user_id) if user_id else None
        if token and user is None:
            st.session_state.pop("session_token", None)

        with st.sidebar:
            st.markdown(
                """
                <div class="cc-sidebar-brand">
                    <h2>🛡️ CivicConnect</h2>
                    <span>Secure Public Service MIS</span>
                </div>
                """,
                unsafe_allow_html=True,
            )

            if user is None:
                pages = ["Home", "Track Complaint", "Sign In", "Register", "Reset Password"]
            else:
                unread = conn.execute(
                    "SELECT COUNT(*) AS c FROM notifications WHERE user_id = ? AND is_read = 0",
                    (user.id,),
                ).fetchone()["c"]
                notif_label = f"Notifications ({unread})" if unread else "Notifications"

                pages = ["Dashboard", "Complaints"]
                if user.role == "CITIZEN":
                    pages.append("Submit Complaint")
                if user.role in ("SUPER_ADMIN", "DEPT_ADMIN", "MONITOR"):
                    pages.append("Analytics & Map")
                if user.role in ("SUPER_ADMIN", "MONITOR"):
                    pages.extend(["Audit Trail", "Security Center"])
                if user.role == "SUPER_ADMIN":
                    pages.append("Admin Panel")
                pages.extend(["Track Complaint", notif_label, "Profile"])

                dept_line = f"<div style='font-size:0.74rem;color:#cbd5e1;margin-top:2px;'>{html.escape(user.department_name)}</div>" if user.department_name else ""
                st.markdown(
                    f"""
                    <div class="cc-user-pill">
                        <div class="uname">{html.escape(user.full_name)}</div>
                        <div class="urole">{html.escape(ROLE_LABELS[user.role])}</div>
                        {dept_line}
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

            cur_nav = st.session_state.get("nav_page")
            if cur_nav not in pages:
                cur_nav = pages[0]
            selected = st.radio("Navigation", pages, index=pages.index(cur_nav), label_visibility="collapsed")
            st.session_state["nav_page"] = selected

            if user is not None:
                st.divider()
                if st.button("Sign Out", use_container_width=True):
                    st.session_state.pop("session_token", None)
                    st.session_state["nav_page"] = "Home"
                    st.rerun()

        if selected == "Home":
            render_landing(conn)
        elif selected == "Track Complaint":
            render_public_track(conn)
        elif selected == "Sign In":
            render_login(conn)
        elif selected == "Register":
            render_register(conn)
        elif selected == "Reset Password":
            render_password_reset(conn)
        elif selected == "Dashboard" and user:
            render_dashboard(conn, user)
        elif selected == "Submit Complaint" and user:
            render_submit_complaint(conn, user)
        elif selected == "Complaints" and user:
            render_complaints(conn, user)
        elif selected == "Analytics & Map" and user:
            render_analytics(conn, user)
        elif selected == "Audit Trail" and user and user.role in ("SUPER_ADMIN", "MONITOR"):
            render_audit_log(conn)
        elif selected == "Security Center" and user and user.role in ("SUPER_ADMIN", "MONITOR"):
            render_security_center(conn)
        elif selected == "Admin Panel" and user and user.role == "SUPER_ADMIN":
            render_admin_panel(conn, user)
        elif selected.startswith("Notifications") and user:
            render_notifications(conn, user)
        elif selected == "Profile" and user:
            render_profile(conn, user)
        else:
            render_landing(conn)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
