"""Public landing, anonymous tracking, and focused Sign In / Register / Password Recovery views."""

from __future__ import annotations

import html
import sqlite3

import streamlit as st

from civicconnect.audit import verify_database_audit_chain
from civicconnect.constants import ROLE_LABELS, STATUS_LABELS
from civicconnect.services import (
    ServiceError,
    login_user,
    public_track_complaint,
    register_citizen,
    request_password_reset,
    reset_password_with_token,
)
from civicconnect.validation import ValidationError
from views.styles import (
    info_card,
    kpi_card,
    overdue_badge,
    page_header,
    priority_badge,
    section_header,
    status_badge,
)

DEMO_QUICK_ACCOUNTS = [
    ("Citizen — Ayesha Siddiqui", "citizen@civicconnect.test"),
    ("Super Administrator — Sara Admin", "admin@civicconnect.test"),
    ("Monitoring Officer — Omar Monitor", "monitor@civicconnect.test"),
    ("Dept Admin (Municipal Works)", "works.admin@civicconnect.test"),
    ("Dept Admin (Water & Sewerage)", "water.admin@civicconnect.test"),
    ("Field Employee (Municipal Works)", "works.field1@civicconnect.test"),
    ("Field Employee (Water & Sewerage)", "water.field1@civicconnect.test"),
]


def render_landing(conn: sqlite3.Connection) -> None:
    page_header(
        "CivicConnect — Citizen Complaint & Public Service Management Portal",
        "Submit municipal service complaints, track resolution progress with cryptographic transparency, and hold every department accountable to clear SLA targets.",
        kicker="Public Digital Civic Services",
    )

    with st.container(border=True):
        hero_l, hero_r = st.columns([1.8, 1.2], vertical_alignment="center")
        with hero_l:
            st.markdown(
                """
                <div style="padding:0.2rem 0.25rem;">
                    <div style="font-size:0.78rem;font-weight:700;color:#2563EB;text-transform:uppercase;letter-spacing:0.06em;">Get Started</div>
                    <h3 style="margin:4px 0 6px 0;color:#0F172A;font-size:1.2rem;">Report Issues or Sign In to Your Service Workspace</h3>
                    <p style="margin:0;color:#475569;font-size:0.89rem;line-height:1.5;">
                        Citizens can submit georeferenced complaints and upload encrypted photo proof. Municipal staff,
                        department administrators, and monitoring officers sign in to manage queues, field tasks, and SLA compliance.
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with hero_r:
            c_in, c_reg = st.columns(2)
            if c_in.button("Sign In", type="primary", use_container_width=True, key="hero_signin"):
                st.session_state["nav_page"] = "Sign In"
                st.rerun()
            if c_reg.button("Register", type="secondary", use_container_width=True, key="hero_register"):
                st.session_state["nav_page"] = "Register"
                st.rerun()
            if st.button("Track Complaint by Code (No Login Required)", type="secondary", use_container_width=True, key="hero_track"):
                st.session_state["nav_page"] = "Track Complaint"
                st.rerun()

    total = conn.execute("SELECT COUNT(*) AS c FROM complaints").fetchone()["c"]
    resolved = conn.execute("SELECT COUNT(*) AS c FROM complaints WHERE status IN ('RESOLVED', 'CLOSED')").fetchone()["c"]
    depts = conn.execute("SELECT COUNT(*) AS c FROM departments WHERE is_active = 1").fetchone()["c"]
    chain_ok, chain_len, _ = verify_database_audit_chain(conn)

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        kpi_card("Complaints Logged", total, icon="📋", accent="#2563EB", tint="#EFF6FF", subtext="Tracked municipal cases")
    with c2:
        kpi_card("Resolved / Closed", resolved, icon="✓", accent="#059669", tint="#ECFDF5", subtext="Verified service completions")
    with c3:
        kpi_card("Service Departments", depts, icon="🏛", accent="#4F46E5", tint="#EEF2FF", subtext="Automated category routing")
    with c4:
        kpi_card(
            "Audit Integrity",
            f"Verified ({chain_len})" if chain_ok else "Alert",
            icon="🛡",
            accent="#0F766E" if chain_ok else "#DC2626",
            tint="#F0FDFA" if chain_ok else "#FEF2F2",
            subtext="Tamper-evident SHA-256 chain",
        )

    section_header("Core Platform Capabilities", "Built for responsive public service delivery and verifiable Information Security.")
    col_a, col_b, col_c = st.columns(3)
    with col_a:
        info_card(
            "End-to-End Complaint Tracking",
            [
                "Unique non-guessable CSPRNG tracking code (CC-XXXX-XXXX)",
                "Georeferenced location pinning & encrypted photo evidence",
                "Anonymous public status lookup with zero PII exposure",
            ],
        )
    with col_b:
        info_card(
            "Department & SLA Handling",
            [
                "Automated routing from service category to department",
                "Priority-scaled SLA due dates & automated escalations",
                "Controlled 9-state workflow with verification before closure",
            ],
        )
    with col_c:
        info_card(
            "Transparency & Auditability",
            [
                "SHA-256 hash-chained immutable security audit trail",
                "5-role RBAC with record-level IDOR access isolation",
                "PBKDF2-HMAC-SHA256 auth & AES-256-GCM encryption at rest",
            ],
        )

    with st.container(border=True):
        section_header("How CivicConnect Works", "Four accountable stages from citizen submission to verified closure.")
        st.markdown(
            """
            <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:0.25rem;">
                <div class="cc-step-card">
                    <div style="font-size:0.72rem;font-weight:700;color:#2563EB;text-transform:uppercase;">1 · Submit</div>
                    <div style="font-size:0.84rem;color:#334155;margin-top:3px;">Citizen logs issue with GPS pin &amp; encrypted photo proof.</div>
                </div>
                <div class="cc-step-card">
                    <div style="font-size:0.72rem;font-weight:700;color:#4F46E5;text-transform:uppercase;">2 · Triage &amp; Assign</div>
                    <div style="font-size:0.84rem;color:#334155;margin-top:3px;">Department Admin sets priority, SLA date &amp; field assignee.</div>
                </div>
                <div class="cc-step-card">
                    <div style="font-size:0.72rem;font-weight:700;color:#7C3AED;text-transform:uppercase;">3 · Resolve</div>
                    <div style="font-size:0.84rem;color:#334155;margin-top:3px;">Field Employee posts updates &amp; resolution evidence.</div>
                </div>
                <div class="cc-step-card">
                    <div style="font-size:0.72rem;font-weight:700;color:#059669;text-transform:uppercase;">4 · Verify &amp; Rate</div>
                    <div style="font-size:0.84rem;color:#334155;margin-top:3px;">Department verifies closure; citizen rates or reopens.</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_auth_portal(conn: sqlite3.Connection, mode: str = "Sign In") -> None:
    """Focused Sign In / Register / Password Recovery view with Back to Landing."""
    with st.container(border=True):
        m_back, m_in, m_reg, m_rst = st.columns([1.15, 1, 1, 1.15], vertical_alignment="center")
        if m_back.button("← Back to Landing", type="secondary", use_container_width=True, key="auth_back_home"):
            st.session_state["nav_page"] = "Home"
            st.rerun()
        if m_in.button("Sign In", type="primary" if mode == "Sign In" else "secondary", use_container_width=True, key="auth_tab_signin"):
            st.session_state["nav_page"] = "Sign In"
            st.rerun()
        if m_reg.button("Register", type="primary" if mode == "Register" else "secondary", use_container_width=True, key="auth_tab_register"):
            st.session_state["nav_page"] = "Register"
            st.rerun()
        if m_rst.button("Reset Password", type="primary" if mode == "Reset Password" else "secondary", use_container_width=True, key="auth_tab_reset"):
            st.session_state["nav_page"] = "Reset Password"
            st.rerun()

    if mode == "Register":
        render_register(conn)
    elif mode == "Reset Password":
        render_password_reset(conn)
    else:
        render_login(conn)


def render_public_track(conn: sqlite3.Connection) -> None:
    page_header(
        "Anonymous Complaint Status Tracker",
        "Privacy-preserving lookup displaying sanitized lifecycle milestones only — zero citizen or staff PII is exposed.",
        kicker="Public Lookup",
    )
    sample_rows = conn.execute(
        "SELECT tracking_code, status FROM complaints ORDER BY created_at DESC LIMIT 8"
    ).fetchall()
    sample_codes = [r["tracking_code"] for r in sample_rows]

    with st.container(border=True):
        section_header("Lookup by Tracking Reference", "Enter your CSPRNG tracking code (e.g. CC-7KQ2-M9XD) or select a sample reference.")
        col1, col2 = st.columns([2, 1])
        with col1:
            code_input = st.text_input("Tracking Reference", placeholder="e.g. CC-7KQ2-M9XD")
        with col2:
            picked = st.selectbox("Quick Sample Code", ["— Select —", *sample_codes])
            if picked != "— Select —" and not code_input:
                code_input = picked

    if code_input:
        result = public_track_complaint(conn, code_input)
        if not result:
            st.warning("No complaint matched that tracking reference.")
            return

        badges = status_badge(result["status"]) + priority_badge(result["priority"])
        if result["is_overdue"]:
            badges += overdue_badge()

        with st.container(border=True):
            st.markdown(
                f"<div style='display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:0.75rem;'>"
                f"<span style='font-size:1.25rem;font-weight:800;color:#0F172A;font-family:Consolas,monospace;'>{html.escape(result['tracking_code'])}</span>"
                f"<div>{badges}</div></div>",
                unsafe_allow_html=True,
            )

            m1, m2, m3, m4 = st.columns(4)
            with m1:
                kpi_card("Department", result["department_name"], icon="🏛", accent="#2563EB", tint="#EFF6FF")
            with m2:
                kpi_card("Category", result["category_name"], icon="🗂", accent="#4F46E5", tint="#EEF2FF")
            with m3:
                kpi_card("Area", result["area"], icon="📍", accent="#0F766E", tint="#F0FDFA")
            with m4:
                kpi_card("Target Date", (result["due_at"] or "—")[:10], icon="⏱", accent="#D97706", tint="#FFFBEB")

            if result["rejection_reason"]:
                st.error(f"Rejection reason: {result['rejection_reason']}")

            section_header("Sanitized Status Timeline", "Role-level status transitions without exposing personal identities.")
            for step in result["history"]:
                role_label = ROLE_LABELS.get(step["actor_role"], "System") if step["actor_role"] else "System"
                st.markdown(
                    f"""
                    <div class="cc-timeline-item">
                        <div style="font-size:0.78rem;color:#64748B;">{html.escape(step['changed_at'][:19].replace('T', ' '))} UTC · by <strong>{html.escape(role_label)}</strong></div>
                        <div style="font-size:0.88rem;font-weight:700;color:#0F172A;">{html.escape(STATUS_LABELS.get(step['new_status'], step['new_status']))}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )


def render_login(conn: sqlite3.Connection) -> None:
    page_header(
        "Sign In to CivicConnect",
        "Protected by salted PBKDF2-HMAC-SHA256 authentication, rate limiting, and signed HMAC-SHA256 sessions.",
        kicker="Step 2 · Authentication",
    )

    col_form, col_demo = st.columns([1.2, 1], gap="large")
    with col_form:
        with st.form("login_form"):
            section_header("Account Credentials", "Sign in with your registered email and password to open your dashboard.")
            email = st.text_input("Email Address", placeholder="citizen@civicconnect.test")
            password = st.text_input("Password", type="password", placeholder="Password123!")
            submitted = st.form_submit_button("Sign In", type="primary", use_container_width=True)
            if submitted:
                try:
                    user, token = login_user(conn, email, password)
                    st.session_state["session_token"] = token
                    st.session_state["nav_page"] = "Dashboard"
                    st.rerun()
                except (ServiceError, ValidationError) as exc:
                    st.error(str(exc))

        a1, a2 = st.columns(2)
        if a1.button("New Citizen? Register", type="secondary", use_container_width=True, key="login_to_reg"):
            st.session_state["nav_page"] = "Register"
            st.rerun()
        if a2.button("Forgot Password?", type="secondary", use_container_width=True, key="login_to_reset"):
            st.session_state["nav_page"] = "Reset Password"
            st.rerun()

    with col_demo:
        with st.container(border=True):
            section_header("Quick Role Access", "Select any portal role to sign in directly (shared password: Password123!).")
            chosen = st.selectbox("Select Role Account", [label for label, _ in DEMO_QUICK_ACCOUNTS])
            if st.button("Sign In with Selected Role", type="secondary", use_container_width=True, key="demo_role_signin"):
                email_map = dict(DEMO_QUICK_ACCOUNTS)
                try:
                    user, token = login_user(conn, email_map[chosen], "Password123!")
                    st.session_state["session_token"] = token
                    st.session_state["nav_page"] = "Dashboard"
                    st.rerun()
                except (ServiceError, ValidationError) as exc:
                    st.error(str(exc))


def render_register(conn: sqlite3.Connection) -> None:
    page_header(
        "Citizen Registration",
        "Create a verified citizen account with input validation and AES-256-GCM phone encryption at rest.",
        kicker="Step 2 · New Citizen Account",
    )

    _, center_col, _ = st.columns([0.6, 1.8, 0.6])
    with center_col:
        with st.form("register_form"):
            section_header("Citizen Profile Details", "Upon registration you will be routed directly to your Citizen Dashboard.")
            full_name = st.text_input("Full Name", placeholder="Ayesha Siddiqui")
            email = st.text_input("Email Address", placeholder="name@example.com")
            phone = st.text_input("Phone Number (optional, encrypted at rest)", placeholder="+92 300 1234567")
            st.info("**Password requirements:** Minimum 8 characters, containing at least 1 letter and 1 number.")
            p1, p2 = st.columns(2)
            pw = p1.text_input("Password", type="password")
            cpw = p2.text_input("Confirm Password", type="password")
            if st.form_submit_button("Create Citizen Account", type="primary", use_container_width=True):
                try:
                    user, token = register_citizen(conn, full_name, email, phone, pw, cpw)
                    st.session_state["session_token"] = token
                    st.session_state["nav_page"] = "Dashboard"
                    st.success(f"Welcome, {user.full_name}!")
                    st.rerun()
                except (ServiceError, ValidationError) as exc:
                    st.error(str(exc))

        if st.button("Already have an account? Sign In", type="secondary", use_container_width=True, key="reg_to_login"):
            st.session_state["nav_page"] = "Sign In"
            st.rerun()


def render_password_reset(conn: sqlite3.Connection) -> None:
    page_header(
        "Password Recovery",
        "Generates a 256-bit CSPRNG token stored only as a SHA-256 digest (single-use, 30-minute expiry).",
        kicker="Account Security",
    )

    _, center_col, _ = st.columns([0.5, 2, 0.5])
    with center_col:
        tab_req, tab_apply = st.tabs(["1. Request Reset Token", "2. Complete Reset"])
        with tab_req:
            with st.form("req_reset_form"):
                section_header("Request Recovery Token", "Enter your account email to generate a single-use reset token.")
                email = st.text_input("Account Email", placeholder="citizen@civicconnect.test")
                if st.form_submit_button("Request Reset Token", type="primary", use_container_width=True):
                    try:
                        raw = request_password_reset(conn, email)
                        st.info("If an active account exists for that email, a reset token has been generated.")
                        if raw:
                            st.warning(f"**Generated Reset Token** (simulated email channel): `{raw}`")
                    except (ServiceError, ValidationError) as exc:
                        st.error(str(exc))

        with tab_apply:
            with st.form("apply_reset_form"):
                section_header("Apply Reset Token", "Tokens expire after 30 minutes and can only be used once.")
                token = st.text_input("Reset Token")
                st.caption("Password must be at least 8 characters with at least 1 letter and 1 number.")
                new_pw = st.text_input("New Password", type="password")
                confirm_pw = st.text_input("Confirm New Password", type="password")
                if st.form_submit_button("Update Password", type="primary", use_container_width=True):
                    try:
                        reset_password_with_token(conn, token, new_pw, confirm_pw)
                        st.success("Password updated successfully. You may now sign in.")
                    except (ServiceError, ValidationError) as exc:
                        st.error(str(exc))
