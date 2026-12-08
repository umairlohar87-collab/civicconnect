# CivicConnect — Information Security Term Project (Python & Streamlit)

**Citizen Complaint & Public Service Management Information System (MIS)**  
**University:** SMIU University  
**Instructor:** Sir Zawar Lodhi  
**Group Members:** Saad Bin Riaz · Umair Hayat · Sikandar Khan  

> Academic prototype using **fictional Karachi municipal sample data** for Information Security demonstration and verification.

---

## 1. Quick Start

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Launch the Streamlit application (auto-initializes and seeds SQLite on first run):
   ```bash
   python -m streamlit run app.py
   ```
   *(On Windows, double-click `run_app.bat`.)*
3. Run the automated security & business-rule tests:
   ```bash
   python -m pytest py_tests -v
   ```
4. Build a clean submission ZIP:
   ```bash
   python package_submission.py
   ```

---

## 2. Information Security Concepts Implemented

| Concept | Mechanism | Module |
|---|---|---|
| **Password Confidentiality** | Salted **PBKDF2-HMAC-SHA256** (210,000 iterations, 16-byte CSPRNG salt) + constant-time `hmac.compare_digest` + dummy-hash timing defense | `civicconnect/security.py` |
| **Encryption at Rest (AEAD)** | **AES-256-GCM** with 96-bit random nonces and Associated Data (AAD) for citizen phone numbers & uploaded evidence photos | `civicconnect/security.py`, `civicconnect/storage.py` |
| **Session Security** | Stateless **HMAC-SHA256** signed tokens (8-hour expiry), tamper detection, and per-request DB active/role re-check | `civicconnect/security.py`, `civicconnect/rbac.py` |
| **Tamper-Evident Audit Chain** | SHA-256 hash-chained `audit_logs` (`prev_hash -> entry_hash`) verifiable from Genesis entry + non-destructive tamper simulation | `civicconnect/audit.py`, `views/security_lab_views.py` |
| **Access Control (RBAC & IDOR)** | 5 roles (`CITIZEN`, `EMPLOYEE`, `DEPT_ADMIN`, `MONITOR`, `SUPER_ADMIN`), SQL record scoping, and `can_view_complaint` guards | `civicconnect/rbac.py`, `civicconnect/services.py` |
| **Workflow Integrity** | Server-side 9-state Finite State Machine (`TRANSITIONS`) + SQL optimistic concurrency (`WHERE id=? AND status=?`) | `civicconnect/workflow.py`, `civicconnect/services.py` |
| **Secure File Upload** | Magic-byte content sniffing (JPEG/PNG/WebP only), size limit, UUID filenames, basename traversal guard, AES-256-GCM disk encryption | `civicconnect/storage.py` |
| **Injection & Abuse Defense** | 100% parameterized SQLite queries, HTML escaping, CSPRNG tracking codes (`CC-XXXX-XXXX`), and fixed-window rate limiting | `civicconnect/db.py`, `civicconnect/security.py` |

---

## 3. Demo Accounts (All use `Password123!`)

Use the **1-Click Demo Login** selector on **Sign In**, or log in manually:

| Role | Email |
|---|---|
| Citizen | `citizen@civicconnect.test` |
| Super Administrator | `admin@civicconnect.test` |
| Monitoring Officer | `monitor@civicconnect.test` |
| Department Admin | `works.admin@civicconnect.test` (`water`, `waste`, `electric`, `parks`, `general`) |
| Field Employee | `works.field1@civicconnect.test` |

---

## 4. HTML & PDF Project Report

- Pre-generated report files are in `reports/`:
  - `reports/CivicConnect_IS_Project_Report.html`
  - `reports/CivicConnect_IS_Project_Report.pdf`
- You can also open **Security Lab & Report** in the Streamlit sidebar to regenerate or customize the report and download `.html`, `.pdf`, or `.zip`.
