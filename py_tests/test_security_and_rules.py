"""Automated security, cryptography, RBAC, workflow, and report tests."""

from __future__ import annotations

import re
import time
from datetime import datetime, timedelta, timezone

import pytest

from civicconnect.audit import append_audit, verify_database_audit_chain
from civicconnect.classifier import suggest_category, suggest_priority
from civicconnect.db import get_connection, init_db
from civicconnect.duplicates import haversine_meters
from civicconnect.report_generator import export_report_pdf, generate_html_report
from civicconnect.rbac import AuthorizationError, CurrentUser, can_view_complaint
from civicconnect.security import (
    create_session_token,
    decrypt_bytes,
    decrypt_text,
    encrypt_bytes,
    encrypt_text,
    generate_reset_token,
    generate_tracking_code,
    hash_password,
    normalize_tracking_code,
    rate_limit,
    reset_rate_limits,
    sniff_image_type,
    verify_audit_rows,
    verify_password,
    verify_session_token,
)
from civicconnect.seed import seed_database
from civicconnect.services import (
    ServiceError,
    accept_task,
    assign_complaint,
    login_user,
    public_track_complaint,
    register_citizen,
    request_password_reset,
    reset_password_with_token,
    submit_complaint,
    submit_resolution,
    verify_and_close,
)
from civicconnect.sla import compute_due_date, is_overdue, is_within_days
from civicconnect.storage import UploadError, read_decrypted_image, save_encrypted_image
from civicconnect.workflow import allowed_transitions, can_transition


def test_pbkdf2_password_hashing_and_verification():
    h1 = hash_password("Password123!")
    h2 = hash_password("Password123!")
    assert h1 != h2  # unique CSPRNG salt each time
    assert h1.startswith("pbkdf2_sha256$210000$")
    assert verify_password("Password123!", h1) is True
    assert verify_password("WrongPass!", h1) is False
    assert verify_password("Password123!", None) is False  # dummy hash timing check


def test_aes256_gcm_encryption_and_tamper_rejection():
    key = b"k" * 32
    secret = b"Confidential Citizen Evidence Bytes"
    blob = encrypt_bytes(secret, aad=b"file-123", key=key)
    assert secret not in blob
    assert decrypt_bytes(blob, aad=b"file-123", key=key) == secret

    # Wrong AAD must fail authentication
    with pytest.raises(Exception):
        decrypt_bytes(blob, aad=b"wrong-aad", key=key)

    # Bit-flipping ciphertext must fail GCM tag verification
    tampered = bytearray(blob)
    tampered[-1] ^= 0xFF
    with pytest.raises(Exception):
        decrypt_bytes(bytes(tampered), aad=b"file-123", key=key)

    enc_phone = encrypt_text("+92 300 1234567", context="user_phone")
    assert enc_phone and enc_phone.startswith("enc:v1:")
    assert decrypt_text(enc_phone, context="user_phone") == "+92 300 1234567"


def test_hmac_session_token_integrity_and_expiry():
    key = b"s" * 32
    tok = create_session_token("user-42", ttl_seconds=60, key=key)
    assert verify_session_token(tok, key=key) == "user-42"

    # Tampered payload rejected
    p, s = tok.split(".", 1)
    bad_tok = p[:-2] + ("AA" if not p.endswith("AA") else "BB") + "." + s
    assert verify_session_token(bad_tok, key=key) is None

    # Expired token rejected
    expired = create_session_token("user-42", ttl_seconds=-5, key=key)
    assert verify_session_token(expired, key=key) is None


def test_magic_byte_sniffing_rejects_disguised_script(tmp_path, monkeypatch):
    import civicconnect.storage as storage_mod

    monkeypatch.setattr(storage_mod, "UPLOAD_DIR", tmp_path / "uploads")

    fake_exe_as_png = b"#!/bin/sh\nrm -rf /\n"
    assert sniff_image_type(fake_exe_as_png) is None
    with pytest.raises(UploadError, match="magic-byte"):
        save_encrypted_image(fake_exe_as_png, "evil.png")

    valid_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    assert sniff_image_type(valid_png) == "image/png"
    saved = save_encrypted_image(valid_png, "../../etc/passwd.png")
    assert saved.file_path.endswith(".png.enc")
    assert "/" not in saved.file_path and "\\" not in saved.file_path
    # Stored bytes on disk must be encrypted, not plaintext PNG
    disk_bytes = (tmp_path / "uploads" / saved.file_path).read_bytes()
    assert not disk_bytes.startswith(b"\x89PNG")
    assert read_decrypted_image(saved.file_path, True) == valid_png


def test_workflow_state_machine_rules():
    assert can_transition("SUBMITTED", "UNDER_REVIEW", "DEPT_ADMIN") is True
    assert can_transition("UNDER_REVIEW", "ASSIGNED", "DEPT_ADMIN") is True
    assert can_transition("ASSIGNED", "IN_PROGRESS", "EMPLOYEE") is True
    assert can_transition("IN_PROGRESS", "RESOLVED", "EMPLOYEE") is True
    assert can_transition("RESOLVED", "CLOSED", "DEPT_ADMIN") is True
    assert can_transition("CLOSED", "REOPENED", "CITIZEN") is True
    assert can_transition("NEEDS_INFO", "UNDER_REVIEW", "CITIZEN") is True

    # Invalid transitions / elevation of privilege checks
    assert can_transition("SUBMITTED", "CLOSED", "DEPT_ADMIN") is False
    assert can_transition("IN_PROGRESS", "RESOLVED", "CITIZEN") is False
    assert can_transition("RESOLVED", "CLOSED", "EMPLOYEE") is False
    assert can_transition("ASSIGNED", "IN_PROGRESS", "MONITOR") is False
    assert can_transition("REJECTED", "UNDER_REVIEW", "SUPER_ADMIN") is False
    assert allowed_transitions("CLOSED", "EMPLOYEE") == []


def test_tracking_codes_sla_classifier_and_haversine():
    codes = {generate_tracking_code() for _ in range(1000)}
    assert len(codes) == 1000
    pat = re.compile(r"^CC-[23456789ABCDEFGHJKMNPQRSTVWXYZ]{4}-[23456789ABCDEFGHJKMNPQRSTVWXYZ]{4}$")
    assert all(pat.match(c) for c in codes)
    assert normalize_tracking_code("  cc-7kq2-m9xd ") == "CC-7KQ2-M9XD"

    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    assert (compute_due_date(8, "MEDIUM", base) - base).days == 8
    assert (compute_due_date(8, "URGENT", base) - base).days == 2
    assert (compute_due_date(1, "URGENT", base) - base).days == 1

    now = datetime(2026, 1, 10, tzinfo=timezone.utc)
    past = datetime(2026, 1, 5, tzinfo=timezone.utc)
    assert is_overdue("IN_PROGRESS", past, now) is True
    assert is_overdue("CLOSED", past, now) is False
    assert is_within_days(past, 14, now) is True
    assert is_within_days(past, 2, now) is False

    cats = [
        {"id": "road", "name": "Road", "keywords": "road,pothole,asphalt"},
        {"id": "light", "name": "Lights", "keywords": "streetlight,street light,bulb"},
    ]
    assert suggest_category("Huge pothole on main road", cats)["id"] == "road"
    assert suggest_priority("Exposed live wire hanging from pole") == "URGENT"

    d = haversine_meters(24.86, 67.0, 24.87, 67.0)
    assert 1100 < d < 1120


def test_rate_limiter_and_reset_token():
    reset_rate_limits()
    for _ in range(3):
        ok, _ = rate_limit("test:key", 3, 60)
        assert ok is True
    ok, retry = rate_limit("test:key", 3, 60)
    assert ok is False and retry >= 1
    raw, hashed = generate_reset_token()
    assert raw != hashed and len(hashed) == 64


def test_end_to_end_database_audit_chain_rbac_and_report(tmp_path, monkeypatch):
    import civicconnect.storage as storage_mod

    monkeypatch.setattr(storage_mod, "UPLOAD_DIR", tmp_path / "uploads")
    db_file = tmp_path / "test.db"
    stats = seed_database(db_file, complaint_count=24)
    assert stats["complaints"] == 24

    conn = get_connection(db_file)
    try:
        # 1. Verify full SHA-256 audit hash chain
        ok, count, err = verify_database_audit_chain(conn)
        assert ok is True and count > 24 and err is None

        # 2. Tamper detection check on copied audit rows
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT id, seq, actor_user_id, action, entity_type, entity_id, details, prev_hash, entry_hash, created_at FROM audit_logs ORDER BY seq ASC"
            ).fetchall()
        ]
        rows[2]["details"] = '{"tampered":true}'
        t_ok, _, t_err = verify_audit_rows(rows)
        assert t_ok is False and "tampered" in t_err.lower()

        # 3. End-to-end login, submit, assign, resolve, close, and IDOR checks
        reset_rate_limits()
        cit, _ = login_user(conn, "citizen@civicconnect.test", "Password123!")
        works_admin, _ = login_user(conn, "works.admin@civicconnect.test", "Password123!")
        water_admin, _ = login_user(conn, "water.admin@civicconnect.test", "Password123!")
        works_emp, _ = login_user(conn, "works.field1@civicconnect.test", "Password123!")

        road_cat = conn.execute("SELECT id FROM categories WHERE name = 'Road Maintenance'").fetchone()
        cid, code = submit_complaint(
            conn,
            cit,
            title="Deep pothole outside main gate",
            description="Large pothole causing traffic hazard for school buses.",
            category_id=road_cat["id"],
            area="Gulshan-e-Iqbal",
            address_text="Main University Road near gate 2",
        )

        # Water dept admin must NOT be able to view/manage Works complaint (IDOR check)
        cmp_row = conn.execute("SELECT citizen_id, department_id FROM complaints WHERE id = ?", (cid,)).fetchone()
        assert can_view_complaint(water_admin, cmp_row["citizen_id"], cmp_row["department_id"], []) is False
        with pytest.raises(AuthorizationError):
            assign_complaint(conn, water_admin, cid, works_emp.employee_id, "HIGH", "2026-12-20")

        # Works admin assigns -> Works employee accepts -> submits without evidence (blocked!) -> submits with evidence -> verify & close
        assign_complaint(conn, works_admin, cid, works_emp.employee_id, "HIGH", "2026-12-20", "Urgent road patch")
        accept_task(conn, works_emp, cid)
        with pytest.raises(ServiceError, match="Photo evidence is required"):
            submit_resolution(conn, works_emp, cid, "Filled the pothole with fresh asphalt.")

        valid_png = b"\x89PNG\r\n\x1a\n" + b"\x01" * 40
        submit_resolution(conn, works_emp, cid, "Filled pothole and leveled surface.", evidence=(valid_png, "done.png"))
        verify_and_close(conn, works_admin, cid, "Inspected and verified.")

        # Public tracker hides PII
        pub = public_track_complaint(conn, code)
        assert pub is not None and pub["status"] == "CLOSED"
        assert "citizen_email" not in pub and "citizen_name" not in pub

        # Password reset single-use flow
        raw_reset = request_password_reset(conn, "bilal@civicconnect.test")
        assert raw_reset is not None
        reset_password_with_token(conn, raw_reset, "NewSecure99!", "NewSecure99!")
        with pytest.raises(ServiceError):
            reset_password_with_token(conn, raw_reset, "AnotherPass1!", "AnotherPass1!")

        # Audit chain remains intact after all operations
        ok2, _, err2 = verify_database_audit_chain(conn)
        assert ok2 is True and err2 is None

        # HTML & PDF Report Generation
        html_str, html_out = generate_html_report(conn, output_path=tmp_path / "report.html")
        assert "CivicConnect" in html_str and "AES-256-GCM" in html_str and html_out.exists()
        pdf_out, _ = export_report_pdf(html_out, tmp_path / "report.pdf", conn)
        assert pdf_out.exists() and pdf_out.stat().st_size > 500
    finally:
        conn.close()
