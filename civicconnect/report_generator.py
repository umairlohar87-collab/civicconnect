"""Academic HTML & PDF Information Security Project Report Generator.

Generates a self-contained, publication-grade HTML report (`reports/CivicConnect_IS_Project_Report.html`)
containing:
- Cover Page & Academic Metadata (customizable Student, Roll No, Course, Instructor, University)
- Executive Summary & Problem Statement
- System Architecture & CIA Triad Diagrams (inline SVG)
- Information Security Implementation Analysis:
  * Authentication (PBKDF2-HMAC-SHA256, timing-attack mitigation, rate limiting)
  * Authorization & RBAC Matrix (5 roles, record-level IDOR scoping)
  * Cryptography at Rest (AES-256-GCM AEAD for PII & evidence files)
  * Integrity & Non-Repudiation (SHA-256 hash-chained audit logs + workflow state machine)
  * Input Validation, SQLi/XSS Prevention & Magic-Byte File Sniffing
- STRIDE Threat Model & OWASP Top 10 Mapping
- Live System & Security Verification Snapshot (real metrics + embedded high-DPI Matplotlib charts)
- Built-in "Download / Print as PDF" button + `@media print` academic formatting
- Automated headless Microsoft Edge PDF rendering (`export_report_pdf`) with Matplotlib fallback.
"""

from __future__ import annotations

import base64
import html
import io
import os
import shutil
import sqlite3
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

from .audit import verify_database_audit_chain
from .constants import OPEN_STATUSES, STATUSES, STATUS_SHORT
from .rbac import CurrentUser
from .reports import compute_report, department_comparison
from .security import BASE_DIR

REPORTS_DIR = BASE_DIR / "reports"
DEFAULT_HTML_PATH = REPORTS_DIR / "CivicConnect_IS_Project_Report.html"
DEFAULT_PDF_PATH = REPORTS_DIR / "CivicConnect_IS_Project_Report.pdf"

EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    shutil.which("msedge") or "",
    shutil.which("google-chrome") or "",
    shutil.which("chromium") or "",
]


def _fig_to_b64(fig: plt.Figure) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=170, bbox_inches="tight")
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _build_charts(rep: dict[str, Any], dept_comp: list[dict[str, Any]]) -> dict[str, str]:
    charts: dict[str, str] = {}

    # 1. Status distribution bar chart
    if rep["by_status"]:
        fig, ax = plt.subplots(figsize=(6.4, 3.2))
        names = [x["name"] for x in rep["by_status"]]
        vals = [x["value"] for x in rep["by_status"]]
        bars = ax.bar(names, vals, color="#1e3a8a")
        ax.set_title("Complaints by Lifecycle Status", fontsize=11, fontweight="bold", color="#0f172a")
        ax.tick_params(axis="x", rotation=28, labelsize=8)
        ax.grid(axis="y", alpha=0.25)
        for b in bars:
            h = b.get_height()
            if h > 0:
                ax.text(b.get_x() + b.get_width() / 2, h + 0.3, str(int(h)), ha="center", va="bottom", fontsize=7.5)
        charts["status"] = _fig_to_b64(fig)

    # 2. Department comparison chart
    if dept_comp:
        fig, ax = plt.subplots(figsize=(6.4, 3.2))
        dnames = [d["Department"].replace(" & ", "\n& ") for d in dept_comp]
        received = [d["Received"] for d in dept_comp]
        closed = [d["Closed"] for d in dept_comp]
        x = range(len(dnames))
        w = 0.38
        ax.bar([i - w / 2 for i in x], received, width=w, label="Received", color="#2563eb")
        ax.bar([i + w / 2 for i in x], closed, width=w, label="Closed", color="#059669")
        ax.set_xticks(list(x))
        ax.set_xticklabels(dnames, fontsize=7.5)
        ax.set_title("Department Workload & Resolution Comparison", fontsize=11, fontweight="bold", color="#0f172a")
        ax.legend(fontsize=8)
        ax.grid(axis="y", alpha=0.25)
        charts["departments"] = _fig_to_b64(fig)

    # 3. Monthly trend chart
    if rep["trend"]:
        fig, ax = plt.subplots(figsize=(6.4, 2.9))
        months = [m["month"] for m in rep["trend"]]
        rec = [m["received"] for m in rep["trend"]]
        cls = [m["closed"] for m in rep["trend"]]
        ax.plot(months, rec, marker="o", linewidth=2, label="Received", color="#1e3a8a")
        ax.plot(months, cls, marker="s", linewidth=2, label="Closed", color="#10b981")
        ax.set_title("Monthly Complaint Trend (Received vs Closed)", fontsize=11, fontweight="bold", color="#0f172a")
        ax.tick_params(axis="x", rotation=25, labelsize=8)
        ax.legend(fontsize=8)
        ax.grid(alpha=0.25)
        charts["trend"] = _fig_to_b64(fig)

    return charts


def generate_html_report(
    conn: sqlite3.Connection,
    student_name: str = "Saad Bin Riaz, Umair Hayat, Sikandar Khan",
    student_ids: str = "CSC-23F-XXX, CSC-23F-XXX, CSC-23F-XXX",
    academic_session: str = "Fall 2026 (2023–2027)",
    roll_number: str = "BSCS / Information Security Group",
    course_name: str = "Information Security (Term Project)",
    instructor_name: str = "Sir Zawar Lodhi",
    university_name: str = "SMIU University",
    output_path: Path | None = None,
) -> tuple[str, Path]:
    """Builds the complete self-contained HTML report and writes it to disk."""
    admin_view = CurrentUser(
        id="report-sys",
        full_name="Report Generator",
        email="system@civicconnect.test",
        phone_masked=None,
        role="SUPER_ADMIN",
        department_id=None,
        department_name=None,
        employee_id=None,
    )
    rep = compute_report(conn, admin_view)
    dept_comp = department_comparison(conn)
    charts = _build_charts(rep, dept_comp)

    chain_ok, chain_count, chain_err = verify_database_audit_chain(conn)
    user_count = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
    att_count = conn.execute("SELECT COUNT(*) AS c FROM complaint_attachments WHERE is_encrypted = 1").fetchone()["c"]
    esc_count = conn.execute("SELECT COUNT(*) AS c FROM escalations").fetchone()["c"]
    recent_audits = conn.execute(
        """
        SELECT a.seq, a.created_at, a.action, a.entity_type, a.prev_hash, a.entry_hash, u.role AS actor_role
        FROM audit_logs a LEFT JOIN users u ON u.id = a.actor_user_id
        ORDER BY a.seq DESC LIMIT 8
        """
    ).fetchall()

    students_list = [s.strip() for s in student_name.split(",") if s.strip()]
    if not students_list:
        students_list = ["Saad Bin Riaz", "Umair Hayat", "Sikandar Khan"]
    ids_list = [i.strip() for i in student_ids.split(",")] if student_ids else []
    students_rows_html = "".join(
        f"""
        <tr>
            <td style="width:60px;text-align:center;font-weight:700;color:#1e3a8a;">{idx}</td>
            <td style="font-weight:600;color:#0f172a;">{html.escape(name)}</td>
            <td style="font-family:Consolas,monospace;color:#1e3a8a;font-weight:600;">{html.escape(ids_list[idx - 1] if idx - 1 < len(ids_list) and ids_list[idx - 1] else "CSC-23F-XXX")}</td>
            <td style="color:#475569;">Project Team Member</td>
        </tr>
        """
        for idx, name in enumerate(students_list, start=1)
    )

    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    date_only = datetime.now(timezone.utc).strftime("%B %d, %Y")
    rate_str = f"{rep['resolution_rate'] * 100:.1f}%" if rep["resolution_rate"] is not None else "N/A"
    avg_close_str = f"{rep['avg_close_days']:.1f} days" if rep["avg_close_days"] is not None else "N/A"
    rating_str = f"{rep['avg_rating']:.2f} / 5.0 ({rep['rating_count']} reviews)" if rep["avg_rating"] is not None else "N/A"

    dept_rows_html = "".join(
        f"""
        <tr>
            <td>{html.escape(str(d['Department']))}</td>
            <td>{d['Received']}</td>
            <td>{d['Open']}</td>
            <td>{d['Closed']}</td>
            <td>{d['Overdue']}</td>
            <td>{d['Avg Close (Days)'] if d['Avg Close (Days)'] is not None else '—'}</td>
            <td>{d['Avg Rating'] if d['Avg Rating'] is not None else '—'}</td>
            <td>{d['Field Staff']}</td>
        </tr>
        """
        for d in dept_comp
    )

    audit_rows_html = "".join(
        f"""
        <tr>
            <td>#{r['seq']}</td>
            <td>{html.escape(r['created_at'][:19].replace('T', ' '))}</td>
            <td>{html.escape(r['actor_role'] or 'SYSTEM')}</td>
            <td><code>{html.escape(r['action'])}</code></td>
            <td>{html.escape(r['entity_type'])}</td>
            <td><code>{html.escape(r['prev_hash'][:12])}…</code></td>
            <td><code>{html.escape(r['entry_hash'][:12])}…</code></td>
        </tr>
        """
        for r in recent_audits
    )

    chain_badge = (
        f'<span class="badge badge-green">VERIFIED ({chain_count} entries, 0 breaks)</span>'
        if chain_ok
        else f'<span class="badge badge-red">TAMPER DETECTED: {html.escape(chain_err or "")}</span>'
    )

    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>CivicConnect — Information Security Project Report</title>
<style>
  :root {{
    --navy: #0f172a;
    --blue: #1e3a8a;
    --accent: #2563eb;
    --teal: #0f766e;
    --slate: #475569;
    --border: #cbd5e1;
    --bg: #f8fafc;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, Roboto, Helvetica, Arial, sans-serif;
    color: #1e293b;
    background: var(--bg);
    margin: 0;
    padding: 0;
    line-height: 1.6;
  }}
  .toolbar {{
    position: sticky;
    top: 0;
    z-index: 100;
    background: var(--navy);
    color: #fff;
    padding: 12px 24px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    box-shadow: 0 2px 10px rgba(0,0,0,0.18);
  }}
  .toolbar .title {{ font-weight: 700; font-size: 0.95rem; }}
  .btn-print {{
    background: #2563eb;
    color: #fff;
    border: none;
    padding: 9px 18px;
    border-radius: 8px;
    font-weight: 600;
    cursor: pointer;
    font-size: 0.9rem;
  }}
  .btn-print:hover {{ background: #1d4ed8; }}
  .container {{
    max-width: 960px;
    margin: 28px auto;
    background: #fff;
    padding: 48px 54px;
    border-radius: 12px;
    box-shadow: 0 4px 20px rgba(15, 23, 42, 0.08);
  }}
  .cover {{
    border: 2px solid var(--blue);
    border-radius: 14px;
    padding: 36px 38px;
    background: linear-gradient(180deg, #ffffff 0%, #eff6ff 100%);
    margin-bottom: 36px;
    page-break-after: always;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    min-height: 248mm;
  }}
  .cover-uni-banner {{
    text-align: center;
    border-bottom: 2px solid #bfdbfe;
    padding-bottom: 20px;
    margin-bottom: 24px;
  }}
  .cover-uni-name {{
    font-size: 1.75rem;
    font-weight: 800;
    letter-spacing: 0.06em;
    color: var(--blue);
    text-transform: uppercase;
    margin: 0;
  }}
  .cover-dept {{
    font-size: 0.96rem;
    color: var(--slate);
    font-weight: 600;
    margin-top: 4px;
  }}
  .cover-pill {{
    display: inline-block;
    margin-top: 12px;
    padding: 5px 16px;
    background: var(--navy);
    color: #fff;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 700;
    letter-spacing: 0.1em;
    text-transform: uppercase;
  }}
  .cover-title-block {{
    text-align: center;
    padding: 12px 10px 20px 10px;
  }}
  .cover h1 {{
    font-size: 2.05rem;
    color: var(--navy);
    margin: 8px 0 12px 0;
    line-height: 1.25;
  }}
  .cover .subtitle {{
    font-size: 1.02rem;
    color: var(--slate);
    margin: 0 auto;
    max-width: 680px;
  }}
  .cover-section-title {{
    font-size: 0.8rem;
    text-transform: uppercase;
    letter-spacing: 0.09em;
    color: var(--blue);
    font-weight: 800;
    margin: 18px 0 8px 0;
  }}
  .cover-members-table {{
    width: 100%;
    border-collapse: collapse;
    background: #fff;
    border: 1px solid var(--border);
    border-radius: 8px;
    overflow: hidden;
    margin: 0 0 16px 0;
  }}
  .cover-members-table th {{
    background: #1e3a8a;
    color: #fff;
    font-size: 0.82rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }}
  .meta-grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px 20px;
    background: #fff;
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 16px 20px;
    margin-top: 8px;
  }}
  .meta-item label {{
    display: block;
    font-size: 0.72rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: #64748b;
    font-weight: 700;
  }}
  .meta-item span {{
    font-size: 0.98rem;
    font-weight: 700;
    color: var(--navy);
  }}
  .cover-sign-grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 28px;
    margin-top: 22px;
    padding-top: 16px;
    border-top: 1px dashed #94a3b8;
  }}
  .sign-box {{
    font-size: 0.84rem;
    color: var(--slate);
  }}
  .sign-line {{
    border-bottom: 1px solid #64748b;
    height: 26px;
    margin-bottom: 5px;
  }}
  h2 {{
    color: var(--blue);
    border-bottom: 2px solid #dbeafe;
    padding-bottom: 6px;
    margin-top: 32px;
    font-size: 1.32rem;
    page-break-after: avoid;
  }}
  h3 {{
    color: var(--navy);
    margin-top: 20px;
    font-size: 1.06rem;
    page-break-after: avoid;
  }}
  p, li {{ font-size: 0.95rem; }}
  .kpi-grid {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 12px;
    margin: 18px 0;
  }}
  .kpi {{
    background: #f8fafc;
    border: 1px solid var(--border);
    border-top: 3px solid var(--accent);
    border-radius: 8px;
    padding: 12px 14px;
  }}
  .kpi .val {{ font-size: 1.35rem; font-weight: 700; color: var(--navy); }}
  .kpi .lbl {{ font-size: 0.78rem; color: var(--slate); }}
  table {{
    width: 100%;
    border-collapse: collapse;
    margin: 14px 0 22px 0;
    font-size: 0.86rem;
    page-break-inside: avoid;
  }}
  th, td {{
    border: 1px solid var(--border);
    padding: 8px 10px;
    text-align: left;
  }}
  th {{
    background: #eff6ff;
    color: var(--navy);
    font-weight: 700;
  }}
  tr:nth-child(even) td {{ background: #f8fafc; }}
  code {{
    font-family: Consolas, Menlo, Monaco, monospace;
    background: #f1f5f9;
    padding: 1px 5px;
    border-radius: 4px;
    font-size: 0.84em;
    color: #0f172a;
  }}
  .badge {{
    display: inline-block;
    padding: 3px 10px;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 700;
  }}
  .badge-green {{ background: #dcfce7; color: #166534; border: 1px solid #86efac; }}
  .badge-red {{ background: #fee2e2; color: #991b1b; border: 1px solid #fca5a5; }}
  .callout {{
    background: #f0f9ff;
    border-left: 4px solid var(--accent);
    padding: 12px 16px;
    border-radius: 6px;
    margin: 14px 0;
    page-break-inside: avoid;
  }}
  .chart-box {{
    text-align: center;
    margin: 16px 0;
    page-break-inside: avoid;
  }}
  .chart-box img {{
    max-width: 100%;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
    padding: 6px;
    background: #fff;
  }}
  .toc {{
    background: #f8fafc;
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 16px 22px;
    margin-bottom: 28px;
  }}
  .toc ol {{ margin: 8px 0 0 0; padding-left: 20px; }}
  .footer-note {{
    margin-top: 36px;
    padding-top: 14px;
    border-top: 1px solid var(--border);
    font-size: 0.82rem;
    color: var(--slate);
    text-align: center;
  }}
  @page {{
    size: A4;
    margin: 16mm 15mm;
  }}
  @media print {{
    body {{ background: #fff; }}
    .toolbar {{ display: none !important; }}
    .container {{
      box-shadow: none;
      margin: 0;
      padding: 0;
      max-width: 100%;
    }}
    .cover {{ margin-bottom: 0; }}
  }}
</style>
</head>
<body>

<div class="toolbar">
  <div class="title">CivicConnect — Information Security Project Report (Print-Ready)</div>
  <button class="btn-print" onclick="window.print()">Download / Save as PDF</button>
</div>

<div class="container">
  <div class="cover">
    <div>
      <div class="cover-uni-banner">
        <div class="cover-uni-name">{html.escape(university_name)}</div>
        <div class="cover-dept">Department of Computer Science &amp; Information Technology</div>
        <div class="cover-pill">{html.escape(course_name)}</div>
      </div>

      <div class="cover-title-block">
        <h1>CivicConnect: Secure Citizen Complaint &amp; Public Service Management Information System</h1>
        <div class="subtitle">
          Python &amp; Streamlit Application Implementing Cryptographic Confidentiality (PBKDF2-HMAC-SHA256 &amp; AES-256-GCM),
          Server-Side RBAC, Tamper-Evident SHA-256 Hash-Chained Auditing, and STRIDE Threat Mitigation
        </div>
      </div>

      <div class="cover-section-title">Submitted By (Project Group Members)</div>
      <table class="cover-members-table">
        <thead>
          <tr>
            <th style="width:60px;text-align:center;">S.No</th>
            <th>Student Full Name</th>
            <th>Student ID</th>
            <th>Role</th>
          </tr>
        </thead>
        <tbody>
          {students_rows_html}
        </tbody>
      </table>

      <div class="cover-section-title">Course &amp; Submission Details</div>
      <div class="meta-grid">
        <div class="meta-item"><label>Submitted To (Course Instructor)</label><span>{html.escape(instructor_name)}</span></div>
        <div class="meta-item"><label>University / Institution</label><span>{html.escape(university_name)}</span></div>
        <div class="meta-item"><label>Course &amp; Program</label><span>{html.escape(course_name)} · {html.escape(roll_number)}</span></div>
        <div class="meta-item"><label>Academic Session</label><span>{html.escape(academic_session)}</span></div>
        <div class="meta-item"><label>Submission Date</label><span>{html.escape(date_only)}</span></div>
        <div class="meta-item"><label>Document Status</label><span>Final Submission Report</span></div>
      </div>
    </div>

    <div>
      <div class="callout" style="margin-top: 18px;">
        <strong>Academic Declaration:</strong> We declare that this Information Security project and report
        are our original academic implementation using Python, Streamlit, and SQLite with fictional Karachi
        municipal sample data for security demonstration and evaluation.
      </div>

      <div class="cover-sign-grid">
        <div class="sign-box">
          <div class="sign-line"></div>
          <strong>Group Submission:</strong> {html.escape(student_name)}
        </div>
        <div class="sign-box">
          <div class="sign-line"></div>
          <strong>Approved By:</strong> {html.escape(instructor_name)} ({html.escape(university_name)})
        </div>
      </div>
    </div>
  </div>

  <div class="toc">
    <strong>Table of Contents</strong>
    <ol>
      <li>Introduction — Project Overview &amp; Problem Statement</li>
      <li>Methodology — Methods, Techniques &amp; Development Steps</li>
      <li>System Architecture, Backend Tools &amp; Database Implementation</li>
      <li>Information Security Controls Implemented (CIA Triad &amp; AAA)</li>
      <li>Role-Based Access Control (RBAC) &amp; Privacy Matrix</li>
      <li>STRIDE Threat Model &amp; OWASP Top 10 Mitigations</li>
      <li>Live System Metrics, Analytics &amp; Audit Chain Verification</li>
      <li>Research &amp; Data Sources</li>
      <li>Automated Testing &amp; Conclusion</li>
    </ol>
  </div>

  <h2>Abstract</h2>
  <div class="callout" style="background:#f8fafc;border-left-color:#1e3a8a;">
    <p style="margin:0;">
      <strong>CivicConnect</strong> is a secure, role-based Citizen Complaint &amp; Public Service Management Information System (MIS)
      engineered in <strong>Python 3</strong>, <strong>Streamlit</strong>, and <strong>SQLite</strong>. Traditional municipal complaint
      systems suffer from opaque tracking, lost records, broken access control, unencrypted citizen Personally Identifiable Information (PII),
      and non-verifiable audit logs. CivicConnect addresses these challenges through a layered defense-in-depth methodology combining
      <strong>PBKDF2-HMAC-SHA256</strong> salted password hashing (210,000 iterations) with timing-attack mitigation,
      <strong>AES-256-GCM</strong> authenticated encryption at rest for citizen phone numbers and uploaded photo evidence,
      stateless <strong>HMAC-SHA256</strong> session tokens, strict 5-role <strong>RBAC</strong> with record-level IDOR scoping,
      a server-enforced 9-state workflow state machine, magic-byte file content validation, fixed-window rate limiting, and a
      blockchain-style <strong>SHA-256 hash-chained audit trail</strong>. Automated <code>pytest</code> verification and live database
      inspection confirm end-to-end cryptographic integrity, zero PII leakage across public tracking and CSV exports, and reliable
      SLA escalation across {rep['total']} simulated municipal complaints.
    </p>
  </div>

  <h2>1. Introduction</h2>
  <h3>1.1 Brief Overview of the Project</h3>
  <p>
    Public service delivery relies on effective communication between citizens and municipal departments such as Water &amp; Sewerage,
    Solid Waste Management, Municipal Works, Electrical Services, and Parks &amp; Recreation. <strong>CivicConnect</strong> provides a
    centralized digital platform where citizens submit georeferenced complaints with photographic evidence and receive a non-guessable
    CSPRNG tracking code (<code>CC-XXXX-XXXX</code>). Each complaint is automatically routed by category to the responsible department,
    reviewed by a Department Administrator, assigned to a Field Employee for resolution with verified evidence, and monitored by
    Monitoring Officers and Super Administrators via real-time analytics and SLA dashboards.
  </p>

  <h3>1.2 Problem Statement &amp; Challenges Addressed</h3>
  <p>
    Conventional complaint-handling portals and manual register-based processes face critical operational and Information Security vulnerabilities:
  </p>
  <ul>
    <li><strong>Lack of Accountability &amp; Lost Records:</strong> Paper logs and informal channels provide no immutable status history or SLA due-date tracking, causing complaints to stall indefinitely without escalation.</li>
    <li><strong>Broken Access Control &amp; IDOR Exposure:</strong> Weakly scoped web apps often allow users to view or manipulate other citizens' or departments' complaints simply by altering a record ID.</li>
    <li><strong>Unencrypted PII &amp; Evidence Exposure:</strong> Storing plain phone numbers or unencrypted uploaded photos on disk exposes citizen privacy if database backups or storage directories are compromised.</li>
    <li><strong>Weak Authentication &amp; Brute-Force Risk:</strong> Unsalted hashes, missing rate limits, and predictable password-reset links leave user accounts vulnerable to credential stuffing and enumeration attacks.</li>
    <li><strong>Tamperable Audit Logs &amp; Repudiation:</strong> Standard database logs can be silently edited or deleted by insiders without leaving cryptographic proof of tampering.</li>
    <li><strong>Malicious File Uploads:</strong> Trusting file extensions (<code>.png</code>, <code>.jpg</code>) without verifying binary magic bytes allows attackers to upload disguised scripts or polyglot payloads.</li>
  </ul>
  <p>
    CivicConnect directly resolves each of these problems by embedding cryptographic protection, strict server-side authorization,
    automated SLA escalation, and tamper-evident audit chaining into every transaction.
  </p>

  <h3>1.3 Project Objectives</h3>
  <ul>
    <li>Deliver an intuitive, role-aware <strong>Streamlit</strong> portal supporting five distinct roles (Citizen, Field Employee, Department Admin, Monitoring Officer, Super Admin).</li>
    <li>Enforce the <strong>CIA Triad (Confidentiality, Integrity, Availability)</strong> using industry-standard cryptographic primitives via Python's <code>cryptography</code> and <code>hashlib</code> libraries.</li>
    <li>Maintain privacy minimization across anonymous public tracking, role-scoped views, and sanitized CSV analytics exports.</li>
    <li>Validate all security controls and workflow rules through an automated <code>pytest</code> suite and live hash-chain verification.</li>
  </ul>

  <h2>2. Methodology</h2>
  <h3>2.1 Engineering &amp; Security-by-Design Approach</h3>
  <p>
    The project was developed using a <strong>Secure Software Development Lifecycle (S-SDLC)</strong> paired with a
    <strong>Modular Monolith</strong> architecture. Instead of relying on UI-level checks (hiding buttons), all security rules—authentication,
    role authorization, record scoping, input sanitization, state transitions, and cryptographic operations—are isolated inside a
    dedicated Python domain package (<code>civicconnect/</code>) and enforced unconditionally before any database write or file read.
  </p>

  <h3>2.2 Step-by-Step Development Process</h3>
  <div class="chart-box">
    <svg width="820" height="120" viewBox="0 0 820 120" xmlns="http://www.w3.org/2000/svg" style="max-width:100%;border:1px solid #e2e8f0;border-radius:8px;background:#f8fafc;">
      <rect x="12" y="20" width="120" height="78" rx="8" fill="#eff6ff" stroke="#1e3a8a" stroke-width="1.5"/>
      <text x="72" y="44" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#1e3a8a">Step 1</text>
      <text x="72" y="62" text-anchor="middle" font-size="10" fill="#0f172a">STRIDE Threat</text>
      <text x="72" y="76" text-anchor="middle" font-size="10" fill="#0f172a">Modeling</text>

      <line x1="132" y1="59" x2="148" y2="59" stroke="#2563eb" stroke-width="2" marker-end="url(#arrow)"/>

      <rect x="148" y="20" width="120" height="78" rx="8" fill="#eff6ff" stroke="#1e3a8a" stroke-width="1.5"/>
      <text x="208" y="44" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#1e3a8a">Step 2</text>
      <text x="208" y="62" text-anchor="middle" font-size="10" fill="#0f172a">13-Table SQLite</text>
      <text x="208" y="76" text-anchor="middle" font-size="10" fill="#0f172a">Schema &amp; Queries</text>

      <line x1="268" y1="59" x2="284" y2="59" stroke="#2563eb" stroke-width="2" marker-end="url(#arrow)"/>

      <rect x="284" y="20" width="120" height="78" rx="8" fill="#f0fdf4" stroke="#0f766e" stroke-width="1.5"/>
      <text x="344" y="44" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#0f766e">Step 3</text>
      <text x="344" y="62" text-anchor="middle" font-size="10" fill="#0f172a">Crypto &amp; Audit</text>
      <text x="344" y="76" text-anchor="middle" font-size="10" fill="#0f172a">Chain Core</text>

      <line x1="404" y1="59" x2="420" y2="59" stroke="#2563eb" stroke-width="2" marker-end="url(#arrow)"/>

      <rect x="420" y="20" width="120" height="78" rx="8" fill="#fffbeb" stroke="#b45309" stroke-width="1.5"/>
      <text x="480" y="44" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#b45309">Step 4</text>
      <text x="480" y="62" text-anchor="middle" font-size="10" fill="#0f172a">RBAC, Workflow</text>
      <text x="480" y="76" text-anchor="middle" font-size="10" fill="#0f172a">&amp; SLA Services</text>

      <line x1="540" y1="59" x2="556" y2="59" stroke="#2563eb" stroke-width="2" marker-end="url(#arrow)"/>

      <rect x="556" y="20" width="120" height="78" rx="8" fill="#eff6ff" stroke="#1e3a8a" stroke-width="1.5"/>
      <text x="616" y="44" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#1e3a8a">Step 5</text>
      <text x="616" y="62" text-anchor="middle" font-size="10" fill="#0f172a">Streamlit UI &amp;</text>
      <text x="616" y="76" text-anchor="middle" font-size="10" fill="#0f172a">Geospatial Map</text>

      <line x1="676" y1="59" x2="692" y2="59" stroke="#2563eb" stroke-width="2" marker-end="url(#arrow)"/>

      <rect x="692" y="20" width="116" height="78" rx="8" fill="#fef2f2" stroke="#991b1b" stroke-width="1.5"/>
      <text x="750" y="44" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#991b1b">Step 6</text>
      <text x="750" y="62" text-anchor="middle" font-size="10" fill="#0f172a">Pytest Security</text>
      <text x="750" y="76" text-anchor="middle" font-size="10" fill="#0f172a">&amp; Audit Testing</text>
    </svg>
  </div>
  <ol>
    <li><strong>Phase 1 — Requirements &amp; Threat Modeling:</strong> Mapped functional complaint workflows across 5 user roles and applied Microsoft's STRIDE methodology to identify spoofing, tampering, repudiation, information disclosure, DoS, and privilege-escalation risks.</li>
    <li><strong>Phase 2 — Relational Schema &amp; Parameterized Data Access:</strong> Designed a normalized 13-table SQLite schema (<code>db.py</code>) with foreign-key constraints, WAL journaling, and 100% parameterized <code>?</code> SQL placeholders to eliminate SQL injection.</li>
    <li><strong>Phase 3 — Cryptographic Engine &amp; Secure Storage:</strong> Built <code>security.py</code> and <code>storage.py</code> implementing key derivation via HMAC-SHA256 subkeys, PBKDF2 password hashing, AES-256-GCM AEAD encryption for phone numbers and photos, magic-byte file sniffing, and SHA-256 audit log chaining.</li>
    <li><strong>Phase 4 — Workflow State Machine, RBAC &amp; Intelligence Modules:</strong> Implemented <code>workflow.py</code> (9-state Finite State Machine), <code>rbac.py</code> (record-level SQL predicates), <code>sla.py</code> (priority-scaled due dates &amp; automatic escalation), <code>duplicates.py</code> (Haversine geospatial proximity), and <code>classifier.py</code> (keyword-based category/priority suggestions).</li>
    <li><strong>Phase 5 — Streamlit Presentation Layer:</strong> Developed modular UI views (<code>views/</code>) with role-gated navigation, interactive maps, Matplotlib analytics, and a Security Operations Center for live hash-chain verification.</li>
    <li><strong>Phase 6 — Automated Security &amp; Functional Testing:</strong> Authored a comprehensive <code>pytest</code> suite verifying cryptographic tamper rejection, timing defense, IDOR blocking, state-machine boundaries, and end-to-end complaint lifecycles.</li>
  </ol>

  <h3>2.3 Key Techniques &amp; Algorithms Applied</h3>
  <table>
    <thead>
      <tr>
        <th>Technique / Algorithm</th>
        <th>Technical Purpose</th>
        <th>Module</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td><strong>PBKDF2-HMAC-SHA256 + Constant-Time Compare</strong></td>
        <td>210,000-iteration key stretching with 16-byte CSPRNG salt and dummy-hash verification to thwart brute-force and user-enumeration timing attacks</td>
        <td><code>security.py</code></td>
      </tr>
      <tr>
        <td><strong>AES-256-GCM (AEAD)</strong></td>
        <td>Provides both confidentiality and integrity tag authentication with 96-bit random nonces and Associated Data (AAD) binding</td>
        <td><code>security.py</code>, <code>storage.py</code></td>
      </tr>
      <tr>
        <td><strong>SHA-256 Hash Chaining</strong></td>
        <td>Links every audit log sequentially via <code>H_n = SHA256(H_{{n-1}} || payload)</code> from Genesis hash <code>0x00..00</code> to detect any alteration or deletion</td>
        <td><code>audit.py</code></td>
      </tr>
      <tr>
        <td><strong>Finite State Machine &amp; Optimistic Locking</strong></td>
        <td>Validates <code>(current_status, target_status, actor_role)</code> tuples and executes atomic <code>WHERE id=? AND status=?</code> updates</td>
        <td><code>workflow.py</code>, <code>services.py</code></td>
      </tr>
      <tr>
        <td><strong>Haversine Distance &amp; Token Similarity</strong></td>
        <td>Detects potential duplicate complaints within a configurable radius (300 m) and time window (14 days) for staff review</td>
        <td><code>duplicates.py</code></td>
      </tr>
      <tr>
        <td><strong>Magic-Byte Content Sniffing</strong></td>
        <td>Inspects binary file headers (<code>FF D8 FF</code>, <code>89 50 4E 47</code>, <code>RIFF..WEBP</code>) instead of trusting file extensions</td>
        <td><code>security.py</code>, <code>storage.py</code></td>
      </tr>
    </tbody>
  </table>

  <h2>3. System Architecture, Backend Tools &amp; Database Implementation</h2>
  <h3>3.1 Layered Modular Monolith Architecture</h3>
  <p>
    The application follows a layered modular monolith architecture in Python (<code>civicconnect/</code> core package + <code>views/</code> UI layer),
    ensuring that every security policy is enforced in the server-side service layer rather than relying on UI hiding.
  </p>

  <div class="chart-box">
    <svg width="820" height="220" viewBox="0 0 820 220" xmlns="http://www.w3.org/2000/svg" style="max-width:100%;border:1px solid #e2e8f0;border-radius:8px;background:#f8fafc;">
      <rect x="20" y="25" width="165" height="170" rx="10" fill="#eff6ff" stroke="#1e3a8a" stroke-width="2"/>
      <text x="102" y="52" text-anchor="middle" font-size="13" font-weight="bold" fill="#0f172a">Streamlit UI Layer</text>
      <text x="102" y="76" text-anchor="middle" font-size="11" fill="#334155">app.py &amp; views/</text>
      <text x="102" y="102" text-anchor="middle" font-size="10.5" fill="#475569">• Public Tracker (No PII)</text>
      <text x="102" y="122" text-anchor="middle" font-size="10.5" fill="#475569">• Role Dashboards</text>
      <text x="102" y="142" text-anchor="middle" font-size="10.5" fill="#475569">• Security Center</text>
      <text x="102" y="162" text-anchor="middle" font-size="10.5" fill="#475569">• Analytics &amp; Map</text>

      <line x1="185" y1="110" x2="225" y2="110" stroke="#2563eb" stroke-width="2.5" marker-end="url(#arrow)"/>

      <rect x="225" y="25" width="190" height="170" rx="10" fill="#f0fdf4" stroke="#0f766e" stroke-width="2"/>
      <text x="320" y="52" text-anchor="middle" font-size="13" font-weight="bold" fill="#0f172a">Security &amp; RBAC Gate</text>
      <text x="320" y="76" text-anchor="middle" font-size="11" fill="#334155">security.py, rbac.py, validation.py</text>
      <text x="320" y="102" text-anchor="middle" font-size="10.5" fill="#475569">• HMAC-SHA256 Sessions</text>
      <text x="320" y="122" text-anchor="middle" font-size="10.5" fill="#475569">• PBKDF2-SHA256 Auth</text>
      <text x="320" y="142" text-anchor="middle" font-size="10.5" fill="#475569">• IDOR Record Scoping</text>
      <text x="320" y="162" text-anchor="middle" font-size="10.5" fill="#475569">• Rate Limiter &amp; Sniffing</text>

      <line x1="415" y1="110" x2="455" y2="110" stroke="#2563eb" stroke-width="2.5" marker-end="url(#arrow)"/>

      <rect x="455" y="25" width="175" height="170" rx="10" fill="#fffbeb" stroke="#b45309" stroke-width="2"/>
      <text x="542" y="52" text-anchor="middle" font-size="13" font-weight="bold" fill="#0f172a">Service &amp; Workflow</text>
      <text x="542" y="76" text-anchor="middle" font-size="11" fill="#334155">services.py, workflow.py</text>
      <text x="542" y="102" text-anchor="middle" font-size="10.5" fill="#475569">• State Machine Checks</text>
      <text x="542" y="122" text-anchor="middle" font-size="10.5" fill="#475569">• SLA Escalation Engine</text>
      <text x="542" y="142" text-anchor="middle" font-size="10.5" fill="#475569">• Duplicate &amp; AI Rules</text>
      <text x="542" y="162" text-anchor="middle" font-size="10.5" fill="#475569">• Optimistic Concurrency</text>

      <line x1="630" y1="110" x2="665" y2="110" stroke="#2563eb" stroke-width="2.5" marker-end="url(#arrow)"/>

      <rect x="665" y="25" width="135" height="170" rx="10" fill="#fef2f2" stroke="#991b1b" stroke-width="2"/>
      <text x="732" y="52" text-anchor="middle" font-size="13" font-weight="bold" fill="#0f172a">Encrypted Store</text>
      <text x="732" y="76" text-anchor="middle" font-size="11" fill="#334155">db.py &amp; storage.py</text>
      <text x="732" y="102" text-anchor="middle" font-size="10.5" fill="#475569">• Parameterized SQLite</text>
      <text x="732" y="122" text-anchor="middle" font-size="10.5" fill="#475569">• AES-256-GCM PII</text>
      <text x="732" y="142" text-anchor="middle" font-size="10.5" fill="#475569">• AES-256-GCM Photos</text>
      <text x="732" y="162" text-anchor="middle" font-size="10.5" fill="#475569">• SHA-256 Audit Chain</text>

      <defs>
        <marker id="arrow" markerWidth="8" markerHeight="8" refX="6" refY="3" orient="auto">
          <path d="M0,0 L0,6 L7,3 z" fill="#2563eb"/>
        </marker>
      </defs>
    </svg>
  </div>

  <h3>3.2 Backend Technology Stack &amp; Tools</h3>
  <table>
    <thead>
      <tr>
        <th>Layer / Category</th>
        <th>Technology / Library</th>
        <th>Purpose in CivicConnect</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td><strong>Core Backend Language</strong></td>
        <td>Python 3 (<code>civicconnect/</code> package)</td>
        <td>Business services, workflow state machine, SLA engine, RBAC scoping, and cryptographic primitives</td>
      </tr>
      <tr>
        <td><strong>Web UI &amp; Routing</strong></td>
        <td>Streamlit (<code>app.py</code>, <code>views/</code>)</td>
        <td>Role-aware interactive portal, dashboards, forms, map rendering (<code>st.map</code>), and Security Operations Center</td>
      </tr>
      <tr>
        <td><strong>Relational Database</strong></td>
        <td>SQLite 3 (<code>sqlite3</code> stdlib, WAL mode)</td>
        <td>Zero-setup ACID storage in <code>py_storage/civicconnect.db</code> using 100% parameterized <code>?</code> queries</td>
      </tr>
      <tr>
        <td><strong>Symmetric Encryption (AEAD)</strong></td>
        <td><code>cryptography</code> (<code>AESGCM</code>)</td>
        <td>AES-256-GCM encryption at rest with 96-bit CSPRNG nonces &amp; AAD tags for phone numbers and evidence files</td>
      </tr>
      <tr>
        <td><strong>Hashing, HMAC &amp; CSPRNG</strong></td>
        <td><code>hashlib</code>, <code>hmac</code>, <code>secrets</code></td>
        <td>PBKDF2-HMAC-SHA256 (210k iterations), HMAC-SHA256 session tokens, SHA-256 audit chain &amp; reset tokens</td>
      </tr>
      <tr>
        <td><strong>Analytics &amp; Visualization</strong></td>
        <td><code>pandas</code>, <code>matplotlib</code></td>
        <td>KPI aggregation, department comparisons, sanitized CSV exports, and high-DPI report charts</td>
      </tr>
      <tr>
        <td><strong>Verification &amp; Packaging</strong></td>
        <td><code>pytest</code>, <code>zipfile</code>, Headless Edge</td>
        <td>Automated security/workflow regression testing, clean ZIP packaging, and print-to-PDF rendering</td>
      </tr>
    </tbody>
  </table>

  <h3>3.3 Database Implementation (15-Table Relational Schema)</h3>
  <p>
    Implemented in <code>civicconnect/db.py</code>, the SQLite engine enables <code>PRAGMA foreign_keys = ON</code> to enforce
    referential integrity and <code>PRAGMA journal_mode = WAL</code> (Write-Ahead Logging) for concurrent read/write stability.
    Every write executes inside an atomic <code>BEGIN IMMEDIATE</code> transaction context manager, and all queries use
    parameterized <code>?</code> placeholders (zero string interpolation) to prevent SQL injection.
  </p>
  <table>
    <thead>
      <tr>
        <th>Table Name</th>
        <th>Primary Purpose</th>
        <th>Key Security &amp; Integrity Columns</th>
      </tr>
    </thead>
    <tbody>
      <tr><td><code>users</code></td><td>All 5 RBAC role accounts</td><td><code>password_hash</code> (PBKDF2), <code>phone_encrypted</code> (AES-GCM), <code>phone_masked</code>, <code>role</code>, <code>is_active</code></td></tr>
      <tr><td><code>password_reset_tokens</code></td><td>Single-use password recovery</td><td><code>token_hash</code> (SHA-256 digest only), <code>expires_at</code>, <code>used_at</code>, <code>ON DELETE CASCADE</code></td></tr>
      <tr><td><code>departments</code></td><td>Municipal service departments</td><td><code>name</code> (UNIQUE), <code>is_active</code> (soft deactivation preserves history)</td></tr>
      <tr><td><code>categories</code></td><td>Complaint types &amp; routing rules</td><td><code>department_id</code> FK, <code>sla_days</code>, <code>default_priority</code>, <code>requires_evidence</code>, <code>keywords</code></td></tr>
      <tr><td><code>complaints</code></td><td>Core complaint records &amp; geolocation</td><td><code>tracking_code</code> (UNIQUE CSPRNG), <code>citizen_id</code>/<code>department_id</code> FKs, <code>status</code>, <code>due_at</code></td></tr>
      <tr><td><code>complaint_attachments</code></td><td>Encrypted photo evidence metadata</td><td><code>file_path</code> (UUID <code>.enc</code>), <code>file_type</code> (sniffed MIME), <code>is_encrypted</code>, <code>uploaded_by_id</code></td></tr>
      <tr><td><code>employees</code></td><td>Staff profile &amp; department link</td><td><code>user_id</code> (UNIQUE FK), <code>department_id</code> FK, <code>job_title</code>, <code>is_active</code></td></tr>
      <tr><td><code>assignments</code></td><td>Field technician assignment history</td><td><code>complaint_id</code>, <code>employee_id</code>, <code>assigned_by_id</code>, <code>unassigned_at</code></td></tr>
      <tr><td><code>status_history</code></td><td>Immutable workflow transition log</td><td><code>old_status</code>, <code>new_status</code>, <code>changed_by_id</code>, <code>reason</code>, <code>changed_at</code></td></tr>
      <tr><td><code>work_updates</code></td><td>Field progress &amp; resolution notes</td><td><code>employee_id</code>, <code>progress_note</code>, <code>is_resolution</code>, <code>attachment_id</code></td></tr>
      <tr><td><code>notifications</code></td><td>In-app workflow &amp; SLA alerts</td><td><code>user_id</code>, <code>event_type</code>, <code>complaint_id</code>, <code>is_read</code></td></tr>
      <tr><td><code>feedback</code></td><td>Citizen post-closure ratings</td><td><code>rating</code> (1–5), <code>cycle</code>, <code>UNIQUE(complaint_id, cycle)</code></td></tr>
      <tr><td><code>escalations</code></td><td>Automated overdue SLA escalations</td><td><code>complaint_id</code>, <code>escalated_to_id</code>, <code>escalated_at</code>, <code>resolved_at</code></td></tr>
      <tr><td><code>audit_logs</code></td><td>Tamper-evident security &amp; action log</td><td><code>seq</code>, <code>prev_hash</code>, <code>entry_hash</code> (SHA-256 chain), <code>actor_user_id</code>, <code>action</code></td></tr>
      <tr><td><code>settings</code></td><td>Admin-configurable thresholds</td><td><code>key</code> (PK: reopen window, duplicate radius/window, max upload MB), <code>value</code></td></tr>
    </tbody>
  </table>

  <h2>4. Information Security Controls Implemented</h2>
  <table>
    <thead>
      <tr>
        <th>Security Pillar</th>
        <th>Mechanism &amp; Standard</th>
        <th>Implementation in Codebase</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td><strong>Password Confidentiality</strong></td>
        <td>Salted PBKDF2-HMAC-SHA256 (210,000 iterations, 16-byte CSPRNG salt, NIST SP 800-132) + dummy-hash timing-attack defense</td>
        <td><code>civicconnect/security.py</code> → <code>hash_password</code>, <code>verify_password</code></td>
      </tr>
      <tr>
        <td><strong>Encryption at Rest (AEAD)</strong></td>
        <td>AES-256-GCM authenticated encryption with 96-bit random nonces and Associated Data (AAD) for phone numbers and evidence photos</td>
        <td><code>civicconnect/security.py</code> → <code>encrypt_bytes</code>, <code>encrypt_text</code>; <code>storage.py</code></td>
      </tr>
      <tr>
        <td><strong>Session Integrity</strong></td>
        <td>Stateless HMAC-SHA256 signed tokens with 8-hour TTL, constant-time <code>hmac.compare_digest</code>, and per-request DB active/role re-check</td>
        <td><code>civicconnect/security.py</code> → <code>create_session_token</code>, <code>verify_session_token</code></td>
      </tr>
      <tr>
        <td><strong>Tamper-Evident Audit Chain</strong></td>
        <td>Blockchain-style SHA-256 hash chaining (<code>entry_hash = SHA256(prev_hash | timestamp | actor | action | entity | details)</code>)</td>
        <td><code>civicconnect/audit.py</code> → <code>append_audit</code>, <code>verify_database_audit_chain</code></td>
      </tr>
      <tr>
        <td><strong>Access Control (RBAC / IDOR)</strong></td>
        <td>Server-side <code>require_user</code>, SQL scope predicates (<code>complaint_scope_sql</code>), and record checks (<code>can_view_complaint</code>)</td>
        <td><code>civicconnect/rbac.py</code>, <code>civicconnect/services.py</code></td>
      </tr>
      <tr>
        <td><strong>Workflow State Integrity</strong></td>
        <td>Strict 9-state Finite State Machine (<code>TRANSITIONS</code>) + SQL optimistic concurrency (<code>WHERE id=? AND status=?</code>)</td>
        <td><code>civicconnect/workflow.py</code>, <code>services.py</code> → <code>_transition</code></td>
      </tr>
      <tr>
        <td><strong>Secure File Uploads</strong></td>
        <td>Magic-byte content sniffing (JPEG/PNG/WebP), size cap, UUID renaming, basename traversal guard, and AES-GCM disk encryption</td>
        <td><code>civicconnect/security.py</code> → <code>sniff_image_type</code>; <code>storage.py</code></td>
      </tr>
      <tr>
        <td><strong>Availability &amp; Anti-Abuse</strong></td>
        <td>Fixed-window rate limiting on login/register/reset/submit + automated SLA overdue escalation sweep</td>
        <td><code>civicconnect/security.py</code> → <code>rate_limit</code>; <code>sla.py</code></td>
      </tr>
      <tr>
        <td><strong>Cryptographic Randomness</strong></td>
        <td>CSPRNG (<code>secrets</code>) tracking codes (30⁸ ≈ 6.56×10¹¹ space) &amp; SHA-256 hashed single-use password reset tokens</td>
        <td><code>civicconnect/security.py</code> → <code>generate_tracking_code</code>, <code>generate_reset_token</code></td>
      </tr>
    </tbody>
  </table>

  <h2>5. Role-Based Access Control (RBAC) &amp; Privacy Minimization Matrix</h2>
  <table>
    <thead>
      <tr>
        <th>Role</th>
        <th>Complaint Visibility Scope</th>
        <th>Permitted Workflow Actions</th>
        <th>Privacy Rule Applied</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td><strong>Citizen</strong></td>
        <td>Own submitted complaints only</td>
        <td>Submit, Provide Info (<code>NEEDS_INFO</code>), Rate &amp; Reopen (<code>CLOSED</code>)</td>
        <td>Sees staff roles, never internal staff names</td>
      </tr>
      <tr>
        <td><strong>Field Employee</strong></td>
        <td>Complaints currently/historically assigned to self</td>
        <td>Accept Task, Flag Task, Add Progress Update, Submit Resolution</td>
        <td>Cannot self-verify or close own work</td>
      </tr>
      <tr>
        <td><strong>Department Admin</strong></td>
        <td>All complaints routed to own department</td>
        <td>Start Review, Request Info, Reject, Assign/Reassign, Verify &amp; Close, Return</td>
        <td>Cannot view or modify other departments' records</td>
      </tr>
      <tr>
        <td><strong>Monitoring Officer</strong></td>
        <td>All complaints system-wide (read-only)</td>
        <td>MIS Dashboards, Escalations, Department Comparison, Audit Trail</td>
        <td>Citizen PII (name, email, phone) is redacted</td>
      </tr>
      <tr>
        <td><strong>Super Administrator</strong></td>
        <td>All complaints &amp; configuration tables</td>
        <td>User/RBAC admin, Departments, Routing Categories, Settings, Security Center</td>
        <td>Self-lockout protection; all changes audit-logged</td>
      </tr>
    </tbody>
  </table>

  <h2>6. STRIDE Threat Model &amp; OWASP Top 10 Mitigations</h2>
  <table>
    <thead>
      <tr>
        <th>STRIDE Category</th>
        <th>Identified Threat</th>
        <th>Implemented Control</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td><strong>Spoofing</strong></td>
        <td>Brute-force login, credential stuffing, or forged session cookies</td>
        <td>Rate limiting (8 attempts / 15 min), PBKDF2-SHA256 (210k), HMAC-SHA256 signed sessions, dummy-hash timing defense</td>
      </tr>
      <tr>
        <td><strong>Tampering</strong></td>
        <td>Altering audit logs, bypassing workflow states, SQL injection, or forging encrypted uploads</td>
        <td>SHA-256 audit hash chain, state machine enforcement, 100% parameterized SQLite queries, AES-256-GCM auth tags</td>
      </tr>
      <tr>
        <td><strong>Repudiation</strong></td>
        <td>Staff or admin denying a status change, rejection, or role modification</td>
        <td>Immutable <code>status_history</code> + hash-chained <code>audit_logs</code> recording actor ID, timestamp, action, and diff</td>
      </tr>
      <tr>
        <td><strong>Information Disclosure</strong></td>
        <td>IDOR across complaints, PII leakage in public tracker/CSV, or raw disk inspection of photos</td>
        <td>Record-level RBAC checks, PII-free public tracking &amp; CSV export, masked phones, AES-256-GCM encrypted attachments</td>
      </tr>
      <tr>
        <td><strong>Denial of Service</strong></td>
        <td>Automated complaint flooding or oversized file upload exhaustion</td>
        <td>Per-user/IP rate limits on registration, reset, and submission; strict upload count (3) and size caps (5 MB)</td>
      </tr>
      <tr>
        <td><strong>Elevation of Privilege</strong></td>
        <td>Employee closing own task, Citizen approving resolution, or Admin deactivating self</td>
        <td>Role matrix inside <code>workflow.py</code>, <code>require_user</code> guards on every service function, self-lockout prevention</td>
      </tr>
    </tbody>
  </table>

  <h2>7. Live System Metrics &amp; Cryptographic Verification Snapshot</h2>
  <p>
    The figures below are queried directly from the live SQLite database at report generation time ({html.escape(now_str)}):
  </p>

  <div class="kpi-grid">
    <div class="kpi"><div class="val">{rep['total']}</div><div class="lbl">Total Complaints</div></div>
    <div class="kpi"><div class="val">{rate_str}</div><div class="lbl">Resolution Rate</div></div>
    <div class="kpi"><div class="val">{avg_close_str}</div><div class="lbl">Avg Time to Close</div></div>
    <div class="kpi"><div class="val">{rep['overdue']}</div><div class="lbl">Currently Overdue (SLA)</div></div>
    <div class="kpi"><div class="val">{user_count}</div><div class="lbl">Registered RBAC Users</div></div>
    <div class="kpi"><div class="val">{att_count}</div><div class="lbl">AES-256-GCM Encrypted Photos</div></div>
    <div class="kpi"><div class="val">{esc_count}</div><div class="lbl">SLA Escalations Logged</div></div>
    <div class="kpi"><div class="val">{rating_str}</div><div class="lbl">Citizen Satisfaction</div></div>
  </div>

  <p><strong>Audit Hash Chain Verification Status:</strong> {chain_badge}</p>

  {f'<div class="chart-box"><img src="data:image/png;base64,{charts["status"]}" alt="Status Chart"></div>' if "status" in charts else ""}
  {f'<div class="chart-box"><img src="data:image/png;base64,{charts["departments"]}" alt="Departments Chart"></div>' if "departments" in charts else ""}
  {f'<div class="chart-box"><img src="data:image/png;base64,{charts["trend"]}" alt="Monthly Trend Chart"></div>' if "trend" in charts else ""}

  <h3>Department Service Comparison</h3>
  <table>
    <thead>
      <tr>
        <th>Department</th><th>Received</th><th>Open</th><th>Closed</th>
        <th>Overdue</th><th>Avg Days</th><th>Avg Rating</th><th>Staff</th>
      </tr>
    </thead>
    <tbody>{dept_rows_html}</tbody>
  </table>

  <h3>Latest SHA-256 Hash-Chained Audit Entries</h3>
  <table>
    <thead>
      <tr>
        <th>Seq</th><th>Timestamp (UTC)</th><th>Actor Role</th><th>Action</th>
        <th>Entity</th><th>Prev Hash</th><th>Entry Hash</th>
      </tr>
    </thead>
    <tbody>{audit_rows_html}</tbody>
  </table>

  <h2>8. Research &amp; Data Sources</h2>
  <h3>8.1 Information Security Standards &amp; Research References</h3>
  <table>
    <thead>
      <tr>
        <th>Standard / Reference</th>
        <th>Scope &amp; Research Basis</th>
        <th>Application in CivicConnect</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td><strong>NIST SP 800-132</strong></td>
        <td><em>Recommendation for Password-Based Key Derivation</em></td>
        <td>Salted PBKDF2-HMAC-SHA256 password hashing with 210,000 iterations and 16-byte CSPRNG salt</td>
      </tr>
      <tr>
        <td><strong>NIST SP 800-38D</strong></td>
        <td><em>Galois/Counter Mode (GCM) Authenticated Encryption</em></td>
        <td>AES-256-GCM AEAD encryption at rest with 96-bit nonces and Associated Data (AAD) for citizen PII and evidence files</td>
      </tr>
      <tr>
        <td><strong>NIST SP 800-63B</strong></td>
        <td><em>Digital Identity Guidelines: Authentication &amp; Lifecycle</em></td>
        <td>Password complexity rules, brute-force rate limiting, constant-time comparison, and single-use SHA-256 reset tokens</td>
      </tr>
      <tr>
        <td><strong>OWASP Top 10 (2021)</strong></td>
        <td><em>Web Application Security Risks (A01, A02, A03, A04, A07, A09)</em></td>
        <td>IDOR prevention via RBAC scoping, parameterized SQLite queries, HTML escaping, and immutable security audit logging</td>
      </tr>
      <tr>
        <td><strong>OWASP File Upload Cheat Sheet</strong></td>
        <td><em>Secure Multipart Upload Validation &amp; Storage</em></td>
        <td>Binary magic-byte content sniffing (JPEG/PNG/WebP), file size limits, UUID renaming, and encrypted off-webroot storage</td>
      </tr>
      <tr>
        <td><strong>Microsoft STRIDE Model</strong></td>
        <td><em>Threat Modeling Methodology</em></td>
        <td>Systematic defense mapping across Spoofing, Tampering, Repudiation, Information Disclosure, DoS, and Elevation of Privilege</td>
      </tr>
      <tr>
        <td><strong>Hash-Chained Audit Logs</strong></td>
        <td><em>Cryptographic Tamper-Evident Append-Only Logging</em></td>
        <td>Sequential SHA-256 chaining (<code>prev_hash &rarr; entry_hash</code>) verified end-to-end from Genesis hash</td>
      </tr>
    </tbody>
  </table>

  <h3>8.2 Operational &amp; Geospatial Data Sources</h3>
  <ul>
    <li><strong>Synthetic Municipal Complaint Dataset (<code>civicconnect/seed.py</code>):</strong> Deterministically generated fictional academic dataset (seed <code>20261207</code>) simulating 6 municipal departments, 7 service categories, 30 RBAC accounts across 5 roles, and 120 realistic public-service complaints processed through the live workflow state machine.</li>
    <li><strong>Geospatial Neighbourhood Reference Points (<code>civicconnect/constants.py</code>):</strong> 12 fictional Karachi neighbourhood coordinates (including Gulshan-e-Iqbal, Clifton, Saddar, North Nazimabad, Korangi, Malir, Lyari, Orangi Town, Gulistan-e-Jauhar, PECHS, Defence (DHA), and Federal B. Area) centered around <code>[24.8846, 67.0700]</code> for Haversine duplicate detection and map plotting.</li>
    <li><strong>Citizen &amp; Field Technician Inputs:</strong> Live form submissions (complaint titles, descriptions, street landmarks, coordinates) and binary JPEG/PNG/WebP evidence photos (plus deterministic placeholder PNGs generated via Python <code>zlib</code> during seeding), all stored encrypted on disk.</li>
    <li><strong>Academic Data Ethics Note:</strong> No external government system or real citizen database is connected; all personally identifiable attributes in the prototype are fictional to ensure ethical academic testing.</li>
  </ul>

  <h2>9. Automated Verification &amp; Conclusion</h2>
  <p>
    CivicConnect demonstrates how a full-featured public service Management Information System can be engineered in
    <strong>Python &amp; Streamlit</strong> with defense-in-depth Information Security controls. Automated <code>pytest</code>
    test suites verify password hashing &amp; constant-time checks, AES-256-GCM authenticated encryption &amp; tamper rejection,
    HMAC session token integrity, SHA-256 audit hash-chain tamper detection, RBAC/IDOR isolation, state machine enforcement,
    and magic-byte upload filtering.
  </p>

  <div class="footer-note">
    CivicConnect Academic Prototype · Generated automatically by <code>civicconnect/report_generator.py</code> · {html.escape(now_str)}
  </div>
</div>

</body>
</html>
"""
    target = output_path or DEFAULT_HTML_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html_doc, encoding="utf-8")
    return html_doc, target


def _find_browser_executable() -> str | None:
    for candidate in EDGE_CANDIDATES:
        if candidate and Path(candidate).exists():
            return candidate
    return None


def export_report_pdf(html_path: Path = DEFAULT_HTML_PATH, pdf_path: Path = DEFAULT_PDF_PATH, conn: sqlite3.Connection | None = None) -> tuple[Path, str]:
    """Converts the HTML report to a crisp PDF via headless Edge/Chrome, with Matplotlib fallback."""
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    browser = _find_browser_executable()
    if browser:
        try:
            file_uri = html_path.resolve().as_uri()
            cmd = [
                browser,
                "--headless",
                "--disable-gpu",
                "--no-sandbox",
                "--print-to-pdf-no-header",
                f"--print-to-pdf={pdf_path.resolve()}",
                file_uri,
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
            if res.returncode == 0 and pdf_path.exists() and pdf_path.stat().st_size > 1024:
                return pdf_path, f"Generated high-fidelity PDF via {Path(browser).name}"
        except Exception:
            pass

    # Fallback: clean summary PDF generated natively via Matplotlib PdfPages
    with PdfPages(pdf_path) as pdf:
        fig = plt.figure(figsize=(8.27, 11.69))
        fig.text(0.5, 0.88, "CivicConnect — Information Security Project Report", ha="center", fontsize=17, fontweight="bold", color="#0f172a")
        fig.text(0.5, 0.84, "Python + Streamlit Secure Citizen Complaint MIS", ha="center", fontsize=11, color="#475569")
        summary_lines = [
            "Security Controls Implemented:",
            "• Salted PBKDF2-HMAC-SHA256 (210,000 iterations) + constant-time verification",
            "• AES-256-GCM Authenticated Encryption at Rest for PII and uploaded photos",
            "• Stateless HMAC-SHA256 signed sessions with 8h expiration",
            "• SHA-256 hash-chained audit logs (tamper-evident from genesis entry)",
            "• 5-role RBAC + IDOR record scoping + server-side state machine",
            "• Magic-byte image sniffing, parameterized SQLite, and fixed-window rate limits",
            "",
            "Note: Open CivicConnect_IS_Project_Report.html in any browser and click",
            "'Download / Save as PDF' for the complete multi-page academic report.",
        ]
        y = 0.75
        for line in summary_lines:
            fig.text(0.1, y, line, fontsize=10.5, color="#1e293b")
            y -= 0.032
        pdf.savefig(fig)
        plt.close(fig)
    return pdf_path, "Generated summary PDF via Matplotlib fallback (open HTML in browser for full print-to-PDF)."
