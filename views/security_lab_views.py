"""Security Operations Center: Audit Integrity Verifier, Cryptography Inspector & RBAC Matrix."""

from __future__ import annotations

import sqlite3

import pandas as pd
import streamlit as st

from civicconnect.audit import verify_database_audit_chain
from civicconnect.security import (
    decrypt_text,
    encrypt_text,
    hash_password,
    verify_audit_rows,
    verify_password,
)
from views.styles import page_header, section_header


def render_security_center(conn: sqlite3.Connection) -> None:
    page_header(
        "Security Operations Center",
        "Verify SHA-256 audit hash-chain integrity, inspect AES-256-GCM encryption at rest, and review RBAC controls.",
        kicker="Information Security & Governance",
    )

    tab_chain, tab_crypto, tab_rbac = st.tabs(
        [
            "Audit Hash-Chain Verifier",
            "Cryptography & Encryption at Rest",
            "RBAC & Threat Controls",
        ]
    )

    with tab_chain:
        with st.container(border=True):
            section_header(
                "SHA-256 Hash-Chained Audit Log Verification",
                "Each audit record computes entry_hash = SHA256(prev_hash | timestamp | actor | action | entity | details). Any historical modification breaks the chain.",
            )
            col_v, col_s = st.columns(2)
            with col_v:
                if st.button("Verify Complete Audit Chain", type="primary", use_container_width=True):
                    ok, checked, err = verify_database_audit_chain(conn)
                    if ok:
                        st.success(f"INTEGRITY VERIFIED: All {checked} sequential audit entries match from Genesis hash.")
                    else:
                        st.error(f"INTEGRITY FAILURE: {err}")

            with col_s:
                if st.button("Run Non-Destructive Tamper Simulation", use_container_width=True):
                    rows = [
                        dict(r)
                        for r in conn.execute(
                            "SELECT id, seq, actor_user_id, action, entity_type, entity_id, details, prev_hash, entry_hash, created_at FROM audit_logs ORDER BY seq ASC"
                        ).fetchall()
                    ]
                    if len(rows) < 2:
                        st.warning("Need at least 2 audit rows.")
                    else:
                        mid = len(rows) // 2
                        original_action = rows[mid]["action"]
                        rows[mid]["action"] = original_action + "_TAMPERED"
                        ok, _, err = verify_audit_rows(rows)
                        st.error(
                            f"Simulated alteration at row #{mid + 1} (`{original_action}` → `{rows[mid]['action']}`): "
                            f"Verifier returned `valid={ok}` — {err}"
                        )

    with tab_crypto:
        c1, c2 = st.columns(2, gap="large")
        with c1:
            with st.container(border=True):
                section_header("PBKDF2-HMAC-SHA256 Password Hashing", "210,000 iterations with 16-byte CSPRNG salt and constant-time verification.")
                sample_pw = st.text_input("Test Password", value="Password123!", key="lab_pw")
                if st.button("Generate Salted PBKDF2 Hash", type="primary", use_container_width=True):
                    h = hash_password(sample_pw)
                    st.code(h, language="text")
                    st.success(f"Constant-time verification result: `{verify_password(sample_pw, h)}`")

        with c2:
            with st.container(border=True):
                section_header("AES-256-GCM Authenticated Encryption (AEAD)", "96-bit random nonce with Associated Data (AAD) tag verification.")
                sample_pii = st.text_input("Sensitive Field (e.g. Phone)", value="+92 300 1234567", key="lab_pii")
                if st.button("Encrypt & Decrypt with AES-256-GCM", type="primary", use_container_width=True):
                    token = encrypt_text(sample_pii, context="sec_center")
                    st.code(token or "", language="text")
                    recovered = decrypt_text(token, context="sec_center")
                    st.info(f"Decrypted with AAD tag verification: `{recovered}`")

        with st.container(border=True):
            section_header("Encrypted Database PII Sample", "Masked UI display alongside AES-256-GCM ciphertext and PBKDF2 hash prefixes.")
            urows = conn.execute(
                "SELECT full_name, role, phone_masked, phone_encrypted, substr(password_hash, 1, 38) AS pw_prefix FROM users WHERE phone_encrypted IS NOT NULL LIMIT 6"
            ).fetchall()
            st.dataframe(pd.DataFrame([dict(r) for r in urows]), use_container_width=True, hide_index=True)

    with tab_rbac:
        with st.container(border=True):
            section_header("Role-Based Access Control (RBAC) & Privacy Matrix", "Enforced server-side across all database queries and workflow transitions.")
            matrix = [
                {"Role": "CITIZEN", "Complaint Scope": "Own complaints only", "Workflow Authority": "Submit, Provide Info, Feedback, Reopen", "Privacy Rule": "Sees staff roles, never internal staff names"},
                {"Role": "EMPLOYEE", "Complaint Scope": "Assigned tasks only", "Workflow Authority": "Accept, Flag, Progress Update, Submit Resolution", "Privacy Rule": "Cannot verify or close own work"},
                {"Role": "DEPT_ADMIN", "Complaint Scope": "Own department only", "Workflow Authority": "Review, Reject, Assign, Verify & Close", "Privacy Rule": "Isolated from other departments"},
                {"Role": "MONITOR", "Complaint Scope": "System-wide (read-only)", "Workflow Authority": "Analytics, Escalations, Audit Trail", "Privacy Rule": "Citizen PII redacted"},
                {"Role": "SUPER_ADMIN", "Complaint Scope": "System-wide + Config", "Workflow Authority": "Users, Depts, Categories, Settings, Security Center", "Privacy Rule": "Self-lockout disabled; full audit"},
            ]
            st.dataframe(pd.DataFrame(matrix), use_container_width=True, hide_index=True)
