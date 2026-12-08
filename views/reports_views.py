"""MIS / DSS Reports, charts, geospatial map, and PII-stripped CSV export."""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from civicconnect.constants import AREA_NAMES
from civicconnect.rbac import CurrentUser
from civicconnect.reports import compute_report, department_comparison, employee_workload
from civicconnect.services import export_sanitized_csv
from views.styles import kpi_card, page_header, section_header


def render_analytics(conn: sqlite3.Connection, user: CurrentUser) -> None:
    page_header(
        "Service Analytics & Geospatial Map",
        "Operational KPIs with stated mathematical definitions · Scoped by RBAC · PII-stripped CSV export",
        kicker="Decision Support & MIS",
    )

    depts = [dict(r) for r in conn.execute("SELECT id, name FROM departments WHERE is_active = 1 ORDER BY name").fetchall()]
    cats = [dict(r) for r in conn.execute("SELECT id, name FROM categories WHERE is_active = 1 ORDER BY name").fetchall()]

    with st.container(border=True):
        section_header("Analytics Filters", "Slice complaint performance by date window, department, category, or neighbourhood.")
        c1, c2, c3, c4, c5 = st.columns(5)
        d_from = c1.date_input("From Date", value=date.today() - timedelta(days=180))
        d_to = c2.date_input("To Date", value=date.today())
        dept_opts = ["ALL", *[d["id"] for d in depts]]
        sel_dept = c3.selectbox("Department", dept_opts, format_func=lambda x: "All Departments" if x == "ALL" else next(d["name"] for d in depts if d["id"] == x))
        cat_opts = ["ALL", *[c["id"] for c in cats]]
        sel_cat = c4.selectbox("Category", cat_opts, format_func=lambda x: "All Categories" if x == "ALL" else next(c["name"] for c in cats if c["id"] == x))
        sel_area = c5.selectbox("Area", ["ALL", *AREA_NAMES])

    rep = compute_report(
        conn,
        user,
        date_from=d_from.strftime("%Y-%m-%d"),
        date_to=d_to.strftime("%Y-%m-%d"),
        department_id=sel_dept,
        category_id=sel_cat,
        area=sel_area,
    )

    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        kpi_card("Complaints", rep["total"], icon="📋", accent="#2563EB", tint="#EFF6FF")
    with k2:
        kpi_card("Resolution Rate", f"{rep['resolution_rate'] * 100:.1f}%" if rep["resolution_rate"] is not None else "—", icon="📈", accent="#059669", tint="#ECFDF5")
    with k3:
        kpi_card("Avg Time to Close", f"{rep['avg_close_days']:.1f} d" if rep["avg_close_days"] is not None else "—", icon="⏱", accent="#4F46E5", tint="#EEF2FF")
    with k4:
        kpi_card("Overdue (Active)", rep["overdue"], icon="⚠", accent="#DC2626" if rep["overdue"] > 0 else "#059669", tint="#FEF2F2" if rep["overdue"] > 0 else "#ECFDF5")
    with k5:
        kpi_card("Citizen Rating", f"{rep['avg_rating']:.2f} / 5" if rep["avg_rating"] is not None else "—", icon="★", accent="#D97706", tint="#FFFBEB")

    col_def, col_csv = st.columns([3, 1], vertical_alignment="center")
    with col_def:
        st.caption(
            "**Metric definitions:** Resolution Rate = (Resolved + Closed) ÷ (Total − Rejected) · "
            "Avg Time to Close = mean(ClosedAt − CreatedAt) over closed complaints · "
            "Overdue = active complaints past target due date."
        )
    with col_csv:
        csv_data = export_sanitized_csv(conn, user)
        st.download_button(
            "Download Sanitized CSV (Zero PII)",
            data=csv_data,
            file_name="civicconnect_sanitized_report.csv",
            mime="text/csv",
            use_container_width=True,
        )

    col_left, col_right = st.columns(2, gap="large")
    with col_left:
        with st.container(border=True):
            section_header("Monthly Trend (Received vs Closed)", "Intake volume compared against verified closures.")
            if rep["trend"]:
                tdf = pd.DataFrame(rep["trend"])
                fig, ax = plt.subplots(figsize=(6, 3.3))
                fig.patch.set_facecolor("#FFFFFF")
                ax.set_facecolor("#FFFFFF")
                ax.plot(tdf["month"], tdf["received"], marker="o", linewidth=2, label="Received", color="#1E3A8A")
                ax.plot(tdf["month"], tdf["closed"], marker="s", linewidth=2, label="Closed", color="#059669")
                ax.tick_params(axis="x", rotation=35, labelsize=8)
                ax.legend(frameon=False)
                ax.grid(alpha=0.25)
                for spine in ("top", "right"):
                    ax.spines[spine].set_visible(False)
                fig.tight_layout()
                st.pyplot(fig)
                plt.close(fig)
            else:
                st.info("No trend data in the selected date range.")

    with col_right:
        with st.container(border=True):
            section_header("Complaints by Category", "Distribution across municipal service categories.")
            if rep["by_category"]:
                cdf = pd.DataFrame(rep["by_category"])
                fig, ax = plt.subplots(figsize=(6, 3.3))
                fig.patch.set_facecolor("#FFFFFF")
                ax.set_facecolor("#FFFFFF")
                ax.barh(cdf["name"][::-1], cdf["value"][::-1], color="#2563EB")
                ax.tick_params(labelsize=8)
                ax.grid(axis="x", alpha=0.25)
                for spine in ("top", "right"):
                    ax.spines[spine].set_visible(False)
                fig.tight_layout()
                st.pyplot(fig)
                plt.close(fig)
            else:
                st.info("No category data in the selected date range.")

    with st.container(border=True):
        section_header("Geospatial Complaint Distribution", f"Plotting {len(rep['points'])} georeferenced complaint pins.")
        if rep["points"]:
            st.map(pd.DataFrame(rep["points"])[["lat", "lon"]])
        else:
            st.info("No coordinate points available for the selected filters.")

    col_d, col_w = st.columns(2, gap="large")
    with col_d:
        with st.container(border=True):
            section_header("Department Comparison", "Cross-department throughput, overdue counts, and citizen ratings.")
            comp = department_comparison(conn)
            if comp:
                st.dataframe(pd.DataFrame(comp).drop(columns=["id"]), use_container_width=True, hide_index=True)
    with col_w:
        with st.container(border=True):
            section_header("Field Employee Workload", "Active assigned tasks vs completed closures per technician.")
            wk = employee_workload(conn, user.department_id if user.role == "DEPT_ADMIN" else sel_dept)
            if wk:
                st.dataframe(pd.DataFrame(wk).drop(columns=["id"]), use_container_width=True, hide_index=True)
