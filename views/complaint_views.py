"""Citizen complaint submission, scoped complaint directory, and workflow detail hub."""

from __future__ import annotations

import html
import sqlite3
from datetime import datetime, timedelta, timezone

import pandas as pd
import streamlit as st

from civicconnect.classifier import suggest_category, suggest_priority
from civicconnect.constants import (
    AREA_COORDS,
    AREA_NAMES,
    PRIORITIES,
    STATUSES,
    STATUS_LABELS,
    STATUS_SHORT,
)
from civicconnect.rbac import AuthorizationError, CurrentUser, can_manage_department
from civicconnect.services import (
    ServiceError,
    accept_task,
    add_work_update,
    assign_complaint,
    flag_task,
    get_complaint_detail,
    list_scoped_complaints,
    provide_info,
    reject_complaint,
    request_info,
    request_reopen,
    return_for_more_work,
    start_review,
    submit_complaint,
    submit_feedback,
    submit_resolution,
    verify_and_close,
)
from civicconnect.storage import UploadError, read_decrypted_image
from civicconnect.validation import ValidationError
from views.styles import (
    kpi_card,
    overdue_badge,
    page_header,
    priority_badge,
    section_header,
    status_badge,
)


def render_submit_complaint(conn: sqlite3.Connection, user: CurrentUser) -> None:
    page_header(
        "Submit Public Service Complaint",
        "AI-assisted department routing · CSPRNG tracking reference · AES-256-GCM encrypted photo evidence",
        kicker="Citizen Intake",
    )
    cats = [
        dict(r)
        for r in conn.execute(
            """
            SELECT c.id, c.name, c.keywords, c.default_priority, c.sla_days, d.name AS dept_name
            FROM categories c JOIN departments d ON d.id = c.department_id
            WHERE c.is_active = 1 AND d.is_active = 1
            ORDER BY c.name ASC
            """
        ).fetchall()
    ]
    if not cats:
        st.error("No active categories are configured.")
        return

    col_left, col_right = st.columns([1.15, 1], gap="large")

    with col_left:
        with st.container(border=True):
            section_header("1. Issue Details & Department Routing", "Describe the problem clearly; routing suggestions update automatically.")
            title = st.text_input("Complaint Title", placeholder="e.g. Large pothole on University Road", key="sub_title")
            description = st.text_area(
                "Description (min 15 characters)",
                placeholder="Describe the issue clearly so the department can locate and resolve it...",
                height=135,
                key="sub_desc",
            )

            combined_text = f"{title} {description}".strip()
            cat_suggestion = suggest_category(combined_text, cats) if combined_text else None
            prio_suggestion = suggest_priority(combined_text) if combined_text else None

            cat_names = [f"{c['name']} → {c['dept_name']} (SLA {c['sla_days']}d)" for c in cats]
            cat_ids = [c["id"] for c in cats]

            default_idx = 0
            if cat_suggestion:
                st.info(
                    f"**Suggested Category:** **{cat_suggestion['name']}**"
                    + (f" · Suggested priority **{prio_suggestion}**" if prio_suggestion else "")
                )
                if cat_suggestion["id"] in cat_ids:
                    default_idx = cat_ids.index(cat_suggestion["id"])

            selected_cat_idx = st.selectbox(
                "Category & Responsible Department",
                range(len(cats)),
                index=default_idx,
                format_func=lambda i: cat_names[i],
            )

        with st.container(border=True):
            section_header("3. Photographic Evidence (Optional)", "Max 3 images · JPEG/PNG/WebP · Validated via binary magic bytes & encrypted on disk.")
            uploads = st.file_uploader(
                "Upload Complaint Photos",
                type=["jpg", "jpeg", "png", "webp"],
                accept_multiple_files=True,
                label_visibility="collapsed",
            )

    with col_right:
        with st.container(border=True):
            section_header("2. Location & Geospatial Pin", "Select the neighbourhood and verify coordinates on the map.")
            area = st.selectbox("Area / Neighbourhood", AREA_NAMES)
            default_lat, default_lng = AREA_COORDS[area]

            address_text = st.text_input("Street / Landmark", placeholder="Opposite main gate, Block 4")
            col_lat, col_lng = st.columns(2)
            lat = col_lat.number_input("Latitude", value=float(default_lat), format="%.5f")
            lng = col_lng.number_input("Longitude", value=float(default_lng), format="%.5f")

            st.map(pd.DataFrame([{"lat": lat, "lon": lng}]), zoom=13)

    if st.button("Submit Complaint", type="primary", use_container_width=True):
        try:
            photo_payloads = [(f.getvalue(), f.name) for f in (uploads or [])]
            cid, tracking = submit_complaint(
                conn,
                user,
                title=title,
                description=description,
                category_id=cat_ids[selected_cat_idx],
                area=area,
                address_text=address_text,
                latitude=lat,
                longitude=lng,
                photos=photo_payloads,
            )
            st.success(f"Complaint submitted! Your tracking reference is **{tracking}**.")
            st.session_state["selected_complaint_id"] = cid
            st.session_state["nav_page"] = "Complaints"
        except (ServiceError, ValidationError, UploadError, AuthorizationError) as exc:
            st.error(str(exc))


def render_complaints(conn: sqlite3.Connection, user: CurrentUser) -> None:
    page_header(
        "Complaints & Workflow Hub",
        "Record-scoped by server-side RBAC (IDOR-protected) · State machine enforced across every transition",
        kicker="Operations",
    )

    with st.expander("Filter Complaints", expanded=False):
        f1, f2, f3, f4, f5 = st.columns(5)
        st_filter = f1.selectbox("Status", ["ALL", *STATUSES])
        pr_filter = f2.selectbox("Priority", ["ALL", *PRIORITIES])
        ar_filter = f3.selectbox("Area", ["ALL", *AREA_NAMES])
        search = f4.text_input("Search Code / Title")
        only_overdue = f5.checkbox("Overdue Only")
    if "f1" not in locals():
        st_filter, pr_filter, ar_filter, search, only_overdue = "ALL", "ALL", "ALL", "", False

    rows = list_scoped_complaints(
        conn,
        user,
        status=st_filter,
        priority=pr_filter,
        area=ar_filter,
        search=search,
        only_overdue=only_overdue,
    )

    if not rows:
        st.info("No complaints match the current filters in your RBAC scope.")
        return

    with st.container(border=True):
        section_header(f"Scoped Complaint Queue ({len(rows)})", "Showing complaints permitted under your active role policy.")
        df = pd.DataFrame(
            [
                {
                    "Code": r["tracking_code"],
                    "Title": r["title"],
                    "Department": r["department_name"],
                    "Area": r["area"],
                    "Priority": r["priority"],
                    "Status": STATUS_SHORT.get(r["status"], r["status"]),
                    "Overdue": "YES" if r["is_overdue"] else "No",
                    "Created": r["created_at"][:10],
                }
                for r in rows
            ]
        )
        st.dataframe(df, use_container_width=True, hide_index=True)

        options = {r["id"]: f"{r['tracking_code']} — {r['title']} [{STATUS_SHORT.get(r['status'], r['status'])}]" for r in rows}
        default_id = st.session_state.get("selected_complaint_id")
        keys = list(options.keys())
        idx = keys.index(default_id) if default_id in keys else 0
        selected_id = st.selectbox("Inspect & Act on Complaint", keys, index=idx, format_func=lambda k: options[k])
        st.session_state["selected_complaint_id"] = selected_id

    detail = get_complaint_detail(conn, user, selected_id)
    if not detail:
        st.error("404 — Complaint not found or outside your authorization scope.")
        return

    _render_complaint_detail(conn, user, detail)


def _render_complaint_detail(conn: sqlite3.Connection, user: CurrentUser, c: dict) -> None:
    badges = status_badge(c["status"]) + priority_badge(c["priority"])
    if c["is_overdue"]:
        badges += overdue_badge()

    with st.container(border=True):
        st.markdown(
            f"""
            <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:10px;margin-bottom:0.85rem;">
                <div>
                    <div style="font-size:0.78rem;font-weight:700;color:#2563EB;font-family:Consolas,monospace;">{html.escape(c['tracking_code'])}</div>
                    <h3 style="margin:2px 0 0 0;font-size:1.25rem;color:#0F172A;">{html.escape(c['title'])}</h3>
                </div>
                <div style="padding-top:4px;">{badges}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if c["possible_duplicate_of_id"]:
            st.warning("Possible duplicate complaint flagged by geospatial/text similarity check (for staff review).")
        if c["info_request"]:
            st.warning(f"**Information Requested:** {c['info_request']}")
        if c["rejection_reason"]:
            st.error(f"**Rejection Reason:** {c['rejection_reason']}")

        m1, m2, m3, m4 = st.columns(4)
        with m1:
            kpi_card("Department", c["department_name"], icon="🏛", accent="#2563EB", tint="#EFF6FF")
        with m2:
            kpi_card("Category", c["category_name"], icon="🗂", accent="#4F46E5", tint="#EEF2FF")
        with m3:
            kpi_card("Area", c["area"], icon="📍", accent="#0F766E", tint="#F0FDFA")
        with m4:
            kpi_card("Due Date", (c["due_at"] or "—")[:10], icon="⏱", accent="#DC2626" if c["is_overdue"] else "#D97706", tint="#FEF2F2" if c["is_overdue"] else "#FFFBEB")

        st.markdown(
            f"""
            <div style="background:#F8FAFC;border:1px solid #E2E8F0;border-radius:10px;padding:0.9rem 1.05rem;margin-top:0.25rem;">
                <div style="font-size:0.76rem;font-weight:700;color:#64748B;text-transform:uppercase;margin-bottom:4px;">Description</div>
                <div style="font-size:0.92rem;color:#1E293B;line-height:1.55;">{html.escape(c['description'])}</div>
                <div style="font-size:0.78rem;color:#64748B;margin-top:8px;">
                    <strong>Location:</strong> {html.escape(c['address_text'])} &nbsp;·&nbsp;
                    <strong>Citizen:</strong> {html.escape(c['citizen_name'])} &nbsp;·&nbsp;
                    <strong>Submitted:</strong> {html.escape(c['created_at'][:19].replace('T', ' '))} UTC
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    if c["attachments"]:
        with st.expander(f"Encrypted Attachments ({len(c['attachments'])}) — Decrypted via RBAC", expanded=True):
            cols = st.columns(min(3, len(c["attachments"])))
            for i, att in enumerate(c["attachments"]):
                try:
                    img_bytes = read_decrypted_image(att["file_path"], bool(att["is_encrypted"]))
                    cols[i % len(cols)].image(img_bytes, caption=f"{att['kind']} · {att['original_name']}", use_container_width=True)
                except Exception as exc:
                    cols[i % len(cols)].error(f"Could not decrypt {att['original_name']}: {exc}")

    _render_action_panels(conn, user, c)

    with st.container(border=True):
        tab_hist, tab_work, tab_fb = st.tabs(["Status Timeline", f"Work Updates ({len(c['work_updates'])})", "Feedback & Escalations"])
        with tab_hist:
            for h in c["history"]:
                actor_lbl = h["actor_name"] or "System"
                reason_html = f'<div style="font-size:0.83rem;color:#475569;margin-top:2px;">{html.escape(h["reason"])}</div>' if h["reason"] else ""
                st.markdown(
                    f"""
                    <div class="cc-timeline-item">
                        <div style="font-size:0.76rem;color:#64748B;">{html.escape(h['changed_at'][:19].replace('T', ' '))} UTC · by <strong>{html.escape(actor_lbl)}</strong></div>
                        <div style="font-size:0.88rem;font-weight:700;color:#0F172A;">{html.escape(STATUS_LABELS.get(h['new_status'], h['new_status']))}</div>
                        {reason_html}
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        with tab_work:
            if not c["work_updates"]:
                st.info("No field work updates recorded yet.")
            for w in c["work_updates"]:
                tag = "RESOLUTION" if w["is_resolution"] else "PROGRESS"
                pill_style = "background:#ECFDF5;color:#065F46;border-color:#A7F3D0;" if w["is_resolution"] else "background:#EEF2FF;color:#3730A3;border-color:#C7D2FE;"
                st.markdown(
                    f"""
                    <div style="border:1px solid #E2E8F0;border-radius:9px;padding:0.7rem 0.9rem;margin-bottom:0.45rem;background:#FFFFFF;">
                        <div style="font-size:0.78rem;color:#64748B;">
                            <span class="cc-badge" style="{pill_style}">{tag}</span>
                            {html.escape(w['created_at'][:16].replace('T', ' '))} · by <strong>{html.escape(w['employee_name'])}</strong>
                        </div>
                        <div style="font-size:0.88rem;color:#0F172A;margin-top:4px;">{html.escape(w['progress_note'])}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        with tab_fb:
            if c["feedbacks"]:
                for fb in c["feedbacks"]:
                    st.success(f"Cycle #{fb['cycle']} Rating: **{fb['rating']}/5**" + (f" — {fb['comment']}" if fb["comment"] else ""))
            else:
                st.caption("No citizen feedback recorded yet.")
            if c["escalations"]:
                section_header("SLA Escalations", "Automatic escalations triggered when target date passed.")
                for es in c["escalations"]:
                    st.warning(f"{es['escalated_at'][:16].replace('T', ' ')} → {es['escalated_to_name']}: {es['reason']}")


def _render_action_panels(conn: sqlite3.Connection, user: CurrentUser, c: dict) -> None:
    cid = c["id"]
    status = c["status"]

    with st.container(border=True):
        section_header("Workflow Actions", "Available transitions enforced by your role and the current lifecycle state.")

        # CITIZEN actions
        if user.role == "CITIZEN" and c["citizen_id"] == user.id:
            if status == "NEEDS_INFO":
                with st.form(f"provide_info_{cid}"):
                    resp = st.text_area("Provide Requested Information")
                    pics = st.file_uploader("Additional Photos (optional)", type=["jpg", "jpeg", "png", "webp"], accept_multiple_files=True)
                    if st.form_submit_button("Send Information to Department", type="primary"):
                        try:
                            provide_info(conn, user, cid, resp, [(p.getvalue(), p.name) for p in (pics or [])])
                            st.success("Response sent.")
                            st.rerun()
                        except (ServiceError, ValidationError, UploadError) as exc:
                            st.error(str(exc))
            elif status == "CLOSED":
                already_rated = any(fb["cycle"] == c["reopen_count"] for fb in c["feedbacks"])
                col_fb, col_re = st.columns(2)
                with col_fb:
                    if not already_rated:
                        with st.form(f"fb_form_{cid}"):
                            rating = st.slider("Rate Resolution (1–5)", 1, 5, 5)
                            comment = st.text_input("Comment (optional)")
                            if st.form_submit_button("Submit Feedback", type="primary"):
                                try:
                                    submit_feedback(conn, user, cid, rating, comment)
                                    st.success("Thank you for your feedback!")
                                    st.rerun()
                                except (ServiceError, ValidationError) as exc:
                                    st.error(str(exc))
                    else:
                        st.info("You already submitted feedback for this closure.")
                with col_re:
                    with st.form(f"reopen_form_{cid}"):
                        reason = st.text_input("Reason to Reopen (within configured reopen window)")
                        if st.form_submit_button("Request Reopening"):
                            try:
                                request_reopen(conn, user, cid, reason)
                                st.success("Complaint reopened.")
                                st.rerun()
                            except (ServiceError, ValidationError) as exc:
                                st.error(str(exc))
            else:
                st.caption("No citizen action required at this stage.")
            return

        # DEPT_ADMIN or SUPER_ADMIN actions
        if can_manage_department(user, c["department_id"]):
            if status in ("SUBMITTED", "REOPENED"):
                if st.button("Start Review", type="primary", key=f"rev_{cid}"):
                    try:
                        start_review(conn, user, cid)
                        st.rerun()
                    except ServiceError as exc:
                        st.error(str(exc))

            if status in ("SUBMITTED", "UNDER_REVIEW", "ASSIGNED", "IN_PROGRESS", "REOPENED"):
                employees = [
                    dict(r)
                    for r in conn.execute(
                        """
                        SELECT e.id, u.full_name, e.job_title
                        FROM employees e JOIN users u ON u.id = e.user_id
                        WHERE e.department_id = ? AND e.is_active = 1 AND u.is_active = 1 AND u.role = 'EMPLOYEE'
                        ORDER BY u.full_name ASC
                        """,
                        (c["department_id"],),
                    ).fetchall()
                ]
                if employees:
                    with st.form(f"assign_{cid}"):
                        emp_idx = st.selectbox(
                            "Assign / Reassign Field Employee",
                            range(len(employees)),
                            format_func=lambda i: f"{employees[i]['full_name']} ({employees[i]['job_title']})",
                        )
                        col_p, col_d = st.columns(2)
                        prio = col_p.selectbox("Priority", PRIORITIES, index=PRIORITIES.index(c["priority"]))
                        def_due = (datetime.now(timezone.utc) + timedelta(days=c["sla_days"])).date()
                        due_d = col_d.date_input("Target Due Date", value=def_due)
                        notes = st.text_input("Assignment Notes (optional)")
                        if st.form_submit_button("Assign / Reassign Task", type="primary"):
                            try:
                                assign_complaint(conn, user, cid, employees[emp_idx]["id"], prio, due_d.strftime("%Y-%m-%d"), notes)
                                st.success("Assigned successfully.")
                                st.rerun()
                            except (ServiceError, ValidationError, AuthorizationError) as exc:
                                st.error(str(exc))

            if status in ("SUBMITTED", "UNDER_REVIEW", "NEEDS_INFO", "REOPENED"):
                col_inf, col_rej = st.columns(2)
                if status in ("SUBMITTED", "UNDER_REVIEW"):
                    with col_inf.form(f"req_info_{cid}"):
                        msg = st.text_input("Information Needed from Citizen")
                        if st.form_submit_button("Request Information"):
                            try:
                                request_info(conn, user, cid, msg)
                                st.rerun()
                            except (ServiceError, ValidationError) as exc:
                                st.error(str(exc))
                with col_rej.form(f"rej_{cid}"):
                    rej_reason = st.text_input("Rejection Reason (min 10 chars, visible to citizen)")
                    if st.form_submit_button("Reject Complaint"):
                        try:
                            reject_complaint(conn, user, cid, rej_reason)
                            st.rerun()
                        except (ServiceError, ValidationError) as exc:
                            st.error(str(exc))

            if status == "RESOLVED":
                col_v, col_r = st.columns(2)
                with col_v.form(f"verify_{cid}"):
                    note = st.text_input("Verification Note (optional)")
                    if st.form_submit_button("Verify & Close Complaint", type="primary"):
                        try:
                            verify_and_close(conn, user, cid, note)
                            st.success("Verified and closed.")
                            st.rerun()
                        except ServiceError as exc:
                            st.error(str(exc))
                with col_r.form(f"return_{cid}"):
                    ret_reason = st.text_input("Explanation for Returning Work")
                    if st.form_submit_button("Return for More Work"):
                        try:
                            return_for_more_work(conn, user, cid, ret_reason)
                            st.rerun()
                        except (ServiceError, ValidationError) as exc:
                            st.error(str(exc))
            return

        # EMPLOYEE actions (only if current active assignee)
        if user.role == "EMPLOYEE" and user.employee_id:
            is_current = any(a["employee_id"] == user.employee_id and a["unassigned_at"] is None for a in c["assignments"])
            if not is_current:
                st.caption("You are not the active assignee for this complaint.")
                return

            if status == "ASSIGNED":
                c1, c2 = st.columns(2)
                if c1.button("Accept & Start Work", type="primary", key=f"acc_{cid}"):
                    try:
                        accept_task(conn, user, cid)
                        st.rerun()
                    except (ServiceError, AuthorizationError) as exc:
                        st.error(str(exc))
                with c2.form(f"flag_{cid}"):
                    flag_reason = st.text_input("Flag Reason (min 10 chars)")
                    if st.form_submit_button("Flag / Return to Review"):
                        try:
                            flag_task(conn, user, cid, flag_reason)
                            st.rerun()
                        except (ServiceError, ValidationError) as exc:
                            st.error(str(exc))

            elif status == "IN_PROGRESS":
                col_u, col_res = st.columns(2)
                with col_u.form(f"upd_{cid}"):
                    note = st.text_area("Add Progress Update")
                    ev = st.file_uploader("Progress Photo (optional)", type=["jpg", "jpeg", "png", "webp"], key=f"up_ev_{cid}")
                    if st.form_submit_button("Save Progress Update"):
                        try:
                            add_work_update(conn, user, cid, note, (ev.getvalue(), ev.name) if ev else None)
                            st.success("Progress saved.")
                            st.rerun()
                        except (ServiceError, ValidationError, UploadError) as exc:
                            st.error(str(exc))

                with col_res.form(f"res_{cid}"):
                    if c["requires_evidence"]:
                        st.warning(f'Category "{c["category_name"]}" requires photo evidence for resolution.')
                    res_note = st.text_area("Resolution Summary (min 10 chars)")
                    res_ev = st.file_uploader("Resolution Evidence Photo", type=["jpg", "jpeg", "png", "webp"], key=f"res_ev_{cid}")
                    if st.form_submit_button("Submit Completed Work", type="primary"):
                        try:
                            submit_resolution(conn, user, cid, res_note, (res_ev.getvalue(), res_ev.name) if res_ev else None)
                            st.success("Submitted for department verification.")
                            st.rerun()
                        except (ServiceError, ValidationError, UploadError) as exc:
                            st.error(str(exc))
        else:
            st.caption("Read-only view for your role.")
