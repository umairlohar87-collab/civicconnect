"""CivicConnect — Python & Streamlit Entry Point.

Run with:
    python -m streamlit run app.py
"""

from __future__ import annotations

import html
import streamlit as st

from civicconnect.db import DB_PATH, get_connection, init_db, is_db_seeded
from civicconnect.rbac import CurrentUser, load_user_by_id
from civicconnect.security import verify_session_token
from civicconnect.seed import seed_database
from views.admin_views import render_admin_panel, render_audit_log
from views.complaint_views import render_complaints, render_submit_complaint
from views.dashboard_views import render_dashboard, render_notifications, render_profile
from views.public_views import (
    render_auth_portal,
    render_landing,
    render_public_track,
)
from views.reports_views import render_analytics
from views.security_lab_views import render_security_center
from views.styles import inject_css, role_badge

st.set_page_config(
    page_title="CivicConnect — Citizen Complaint & Public Service Portal",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

PUBLIC_ROUTES = ("Home", "Sign In", "Register", "Reset Password", "Track Complaint")


def _ensure_ready() -> None:
    if not st.session_state.get("_db_initialized"):
        init_db(DB_PATH)
        if not is_db_seeded(DB_PATH):
            seed_database(DB_PATH, complaint_count=120)
        st.session_state["_db_initialized"] = True


def _permitted_routes(user: CurrentUser) -> list[str]:
    """Ordered post-login routes permitted for the authenticated user's role."""
    routes = ["Dashboard", "Complaints"]
    if user.role == "CITIZEN":
        routes.append("Submit Complaint")
    if user.role in ("SUPER_ADMIN", "DEPT_ADMIN", "MONITOR"):
        routes.append("Analytics & Map")
    if user.role in ("SUPER_ADMIN", "MONITOR"):
        routes.extend(["Audit Trail", "Security Center"])
    if user.role == "SUPER_ADMIN":
        routes.append("Admin Panel")
    routes.extend(["Track Complaint", "Notifications", "Profile"])
    return routes


def _render_public_topbar(active_route: str) -> None:
    """Minimalist top bar for Landing, Auth, and Public Tracker stages."""
    with st.container(border=True):
        col_brand, col_actions = st.columns([1.5, 1.5], vertical_alignment="center")
        with col_brand:
            st.markdown(
                """
                <div class="cc-brand">
                    <div class="cc-brand-logo">CC</div>
                    <div>
                        <div class="cc-brand-title">CivicConnect</div>
                        <div class="cc-brand-sub">Citizen Complaint &amp; Public Service Management Portal</div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        with col_actions:
            if active_route == "Home":
                b1, b2, b3 = st.columns([1.15, 0.9, 0.95], vertical_alignment="center")
                if b1.button("Track Complaint", type="secondary", use_container_width=True, key="pub_track"):
                    st.session_state["nav_page"] = "Track Complaint"
                    st.rerun()
                if b2.button("Sign In", type="secondary", use_container_width=True, key="top_signin"):
                    st.session_state["nav_page"] = "Sign In"
                    st.rerun()
                if b3.button("Register", type="primary", use_container_width=True, key="top_register"):
                    st.session_state["nav_page"] = "Register"
                    st.rerun()
            else:
                b1, b2, b3 = st.columns([1.2, 0.9, 0.9], vertical_alignment="center")
                if b1.button("← Back to Landing", type="secondary", use_container_width=True, key="pub_back_home"):
                    st.session_state["nav_page"] = "Home"
                    st.rerun()
                if b2.button(
                    "Sign In",
                    type="primary" if active_route == "Sign In" else "secondary",
                    use_container_width=True,
                    key="top_signin",
                ):
                    st.session_state["nav_page"] = "Sign In"
                    st.rerun()
                if b3.button(
                    "Register",
                    type="primary" if active_route == "Register" else "secondary",
                    use_container_width=True,
                    key="top_register",
                ):
                    st.session_state["nav_page"] = "Register"
                    st.rerun()


def _render_authenticated_navbar(user: CurrentUser, unread_count: int, routes: list[str], active_route: str) -> None:
    """Post-login top navigation bar starting on Dashboard with role-permitted routes & Logout."""
    with st.container(border=True):
        col_brand, col_actions = st.columns([1.4, 1.6], vertical_alignment="center")
        with col_brand:
            st.markdown(
                """
                <div class="cc-brand">
                    <div class="cc-brand-logo">CC</div>
                    <div>
                        <div class="cc-brand-title">CivicConnect</div>
                        <div class="cc-brand-sub">Citizen Complaint &amp; Public Service Management Portal</div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        with col_actions:
            dept_txt = f" · {html.escape(user.department_name)}" if user.department_name else ""
            notif_cls = "cc-notif-pill" if unread_count > 0 else "cc-notif-pill cc-notif-pill-clear"
            notif_txt = f"🔔 {unread_count} Unread" if unread_count > 0 else "🔔 0"
            u1, u2 = st.columns([3.2, 0.85], vertical_alignment="center")
            with u1:
                st.markdown(
                    f"""
                    <div class="cc-user-meta">
                        <span class="cc-user-name">{html.escape(user.full_name)}</span>
                        <span style="font-size:0.75rem;color:#64748B;">{dept_txt}</span>
                        {role_badge(user.role)}
                        <span class="{notif_cls}">{notif_txt}</span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with u2:
                if st.button("Logout", type="secondary", use_container_width=True, key="top_logout"):
                    st.session_state.pop("session_token", None)
                    st.session_state.pop("selected_complaint_id", None)
                    st.session_state["nav_page"] = "Home"
                    st.rerun()

        st.markdown('<div class="cc-nav-divider"></div>', unsafe_allow_html=True)

        nav_cols = st.columns(len(routes))
        for idx, route in enumerate(routes):
            label = f"Notifications ({unread_count})" if route == "Notifications" and unread_count > 0 else route
            is_active = route == active_route
            if nav_cols[idx].button(
                label,
                type="primary" if is_active else "secondary",
                use_container_width=True,
                key=f"nav_pill_{route}",
            ):
                st.session_state["nav_page"] = route
                st.rerun()

    st.markdown("<div style='height:0.35rem;'></div>", unsafe_allow_html=True)


def main() -> None:
    _ensure_ready()

    conn = get_connection(DB_PATH)
    try:
        token = st.session_state.get("session_token")
        user_id = verify_session_token(token) if token else None
        user = load_user_by_id(conn, user_id) if user_id else None
        if token and user is None:
            st.session_state.pop("session_token", None)

        # Stage 1 & 2: Logged-out flow (Landing -> Sign In / Register / Track)
        if user is None:
            cur_nav = st.session_state.get("nav_page", "Home")
            if cur_nav not in PUBLIC_ROUTES:
                cur_nav = "Home"
            st.session_state["nav_page"] = cur_nav
            inject_css(active_route=f"public_{cur_nav}")

            _render_public_topbar(cur_nav)

            if cur_nav == "Home":
                render_landing(conn)
            elif cur_nav in ("Sign In", "Register", "Reset Password"):
                render_auth_portal(conn, mode=cur_nav)
            elif cur_nav == "Track Complaint":
                render_public_track(conn)
            return

        # Stage 3 & 4: Authenticated flow (Dashboard -> Role-permitted pages)
        unread = conn.execute(
            "SELECT COUNT(*) AS c FROM notifications WHERE user_id = ? AND is_read = 0",
            (user.id,),
        ).fetchone()["c"]

        routes = _permitted_routes(user)
        cur_nav = st.session_state.get("nav_page", "Dashboard")
        if cur_nav not in routes:
            cur_nav = "Dashboard"
        st.session_state["nav_page"] = cur_nav
        inject_css(active_route=f"auth_{user.role}_{cur_nav}")

        _render_authenticated_navbar(user, unread, routes, cur_nav)

        if cur_nav == "Dashboard":
            render_dashboard(conn, user)
        elif cur_nav == "Complaints":
            render_complaints(conn, user)
        elif cur_nav == "Submit Complaint" and user.role == "CITIZEN":
            render_submit_complaint(conn, user)
        elif cur_nav == "Analytics & Map" and user.role in ("SUPER_ADMIN", "DEPT_ADMIN", "MONITOR"):
            render_analytics(conn, user)
        elif cur_nav == "Audit Trail" and user.role in ("SUPER_ADMIN", "MONITOR"):
            render_audit_log(conn)
        elif cur_nav == "Security Center" and user.role in ("SUPER_ADMIN", "MONITOR"):
            render_security_center(conn)
        elif cur_nav == "Admin Panel" and user.role == "SUPER_ADMIN":
            render_admin_panel(conn, user)
        elif cur_nav == "Track Complaint":
            render_public_track(conn)
        elif cur_nav == "Notifications":
            render_notifications(conn, user)
        elif cur_nav == "Profile":
            render_profile(conn, user)
        else:
            render_dashboard(conn, user)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
