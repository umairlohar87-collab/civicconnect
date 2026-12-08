"""Deterministic academic demo data seeder for CivicConnect (Python/SQLite).

Populates realistic fictional Karachi complaints simulated through the real
workflow, complete with PBKDF2-SHA256 user hashes, AES-256-GCM encrypted
phones and placeholder evidence PNGs, and a valid SHA-256 hash-chained audit log.
"""

from __future__ import annotations

import random
import re
import struct
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .audit import append_audit
from .constants import AREAS, PRIORITY_SLA_FACTOR, SETTING_DEFAULTS
from .db import DB_PATH, get_connection, init_db, new_id
from .security import encrypt_text, generate_tracking_code, hash_password, mask_phone
from .sla import format_iso, run_sla_check
from .storage import save_encrypted_image

DEPARTMENTS = [
    ("water", "Water & Sewerage Board", "Water supply, leakages, drainage and sewerage networks.", "Helpdesk ext. 101 (fictional)"),
    ("waste", "Solid Waste Management", "Garbage collection, street sweeping and sanitation.", "Helpdesk ext. 102 (fictional)"),
    ("works", "Municipal Works", "Roads, footpaths, potholes and civil works.", "Helpdesk ext. 103 (fictional)"),
    ("electric", "Electrical Services", "Streetlights and public electrical infrastructure.", "Helpdesk ext. 104 (fictional)"),
    ("parks", "Parks & Recreation", "Parks, playgrounds and public facilities.", "Helpdesk ext. 105 (fictional)"),
    ("general", "General Municipal Services", "Other municipal services not covered elsewhere.", "Helpdesk ext. 100 (fictional)"),
]

CATEGORIES = [
    {
        "name": "Water Supply & Leakage", "dept": "water", "sla": 3, "priority": "HIGH", "evidence": False,
        "description": "No water, low pressure, burst or leaking pipes, contaminated supply.",
        "keywords": "water,leak,leakage,pipe,burst,supply,tap,no water,contaminated,pressure,valve",
        "titles": ["Burst water main flooding the street", "No water supply for three days", "Leaking pipe outside house wasting water", "Dirty, smelly water from taps", "Very low water pressure in the block"],
    },
    {
        "name": "Waste Collection & Sanitation", "dept": "waste", "sla": 2, "priority": "MEDIUM", "evidence": True,
        "description": "Missed garbage collection, overflowing bins, illegal dumping.",
        "keywords": "garbage,waste,trash,rubbish,dump,dumping,bin,collection,sanitation,smell,litter,kachra",
        "titles": ["Garbage not collected for a week", "Overflowing community bin attracting animals", "Illegal dumping on empty plot", "Burning of rubbish near homes", "Street not swept, litter everywhere"],
    },
    {
        "name": "Road Maintenance", "dept": "works", "sla": 10, "priority": "MEDIUM", "evidence": True,
        "description": "Potholes, damaged roads, broken footpaths and speed breakers.",
        "keywords": "road,pothole,potholes,asphalt,crack,footpath,pavement,speed breaker,damaged road,broken road",
        "titles": ["Large pothole on main road", "Road surface broken after rains", "Damaged footpath is unsafe for pedestrians", "Deep crack across the road near school", "Unmarked speed breaker causing accidents"],
    },
    {
        "name": "Drainage & Sewage", "dept": "water", "sla": 4, "priority": "HIGH", "evidence": False,
        "description": "Blocked drains, overflowing sewage, open manholes.",
        "keywords": "drain,drainage,sewage,sewer,gutter,manhole,overflow,blocked drain,flooding,rainwater,nala",
        "titles": ["Sewage overflowing into the street", "Open manhole without cover", "Blocked drain causing water logging", "Gutter overflow near market", "Rainwater not draining from road"],
    },
    {
        "name": "Streetlights & Public Electricity", "dept": "electric", "sla": 5, "priority": "MEDIUM", "evidence": False,
        "description": "Faulty streetlights, exposed wires, damaged electric poles.",
        "keywords": "streetlight,street light,light,lamp,pole,wire,electric,electricity,dark,bulb",
        "titles": ["Streetlights not working on the whole street", "Exposed live wire hanging from pole", "Streetlight on all day", "Leaning electric pole after storm", "Dark lane due to broken lamp"],
    },
    {
        "name": "Parks & Public Facilities", "dept": "parks", "sla": 14, "priority": "LOW", "evidence": False,
        "description": "Damaged park equipment, public toilets, benches, trees.",
        "keywords": "park,playground,bench,garden,tree,public toilet,swing,grass,fountain,facility",
        "titles": ["Broken swings in children's park", "Public toilet locked and dirty", "Fallen tree blocking park path", "Park lights and benches damaged", "Park grass and plants not maintained"],
    },
    {
        "name": "Other Municipal Services", "dept": "general", "sla": 14, "priority": "LOW", "evidence": False,
        "description": "Any other municipal issue — encroachments, stray animals, signboards.",
        "keywords": "stray,encroachment,noise,signboard,sign,animal,dogs",
        "titles": ["Encroachment blocking the footpath", "Stray dogs pack near school", "Missing street name signboard", "Abandoned vehicle on roadside"],
    },
]

DESCRIPTIONS = [
    "This problem has been there for several days and residents are facing difficulty. Please send someone to check.",
    "Many people pass through here daily including children going to school. It is becoming dangerous.",
    "We have reported this informally before but nothing has been done. Kindly resolve it soon.",
    "The issue started after the recent rain and is getting worse every day.",
    "Shopkeepers and residents of the area are all affected. Requesting urgent attention.",
]
STREETS = ["Main Boulevard", "Street 4", "Block 7 lane", "near the community centre", "opposite the bus stop", "behind the market", "near Government School", "Plot 112 road", "near the mosque", "service road"]
WORK_NOTES = [
    "Site inspected and measured. Material requested from store.",
    "Crew arrived on site; area cordoned off for safety.",
    "Temporary fix applied, permanent repair scheduled.",
    "Waiting for equipment; resuming work tomorrow.",
]
RESOLUTION_NOTES = [
    "Repair completed and site cleaned. Verified working.",
    "Issue fixed; replaced damaged part and tested.",
    "Work completed as per standard; area restored.",
    "Completed the job and removed debris from the site.",
]
FEEDBACK_COMMENTS = {
    5: ["Very quick response, thank you!", "Excellent work by the team.", "Problem fixed properly. Great service."],
    4: ["Fixed, but took a little longer than expected.", "Good work, thanks."],
    3: ["Resolved eventually, communication could be better.", "Okay job."],
    2: ["Took too long and the fix looks temporary.", "Had to follow up many times."],
    1: ["Problem is still partly there.", "Very slow, not satisfied."],
}
CITIZENS = [
    ("Ayesha Siddiqui", "citizen@civicconnect.test", "+92 300 0000001"),
    ("Bilal Ahmed", "bilal@civicconnect.test", "+92 300 0000002"),
    ("Sana Malik", "sana@civicconnect.test", "+92 300 0000003"),
    ("Usman Khan", "usman@civicconnect.test", None),
    ("Fatima Raza", "fatima@civicconnect.test", "+92 300 0000005"),
    ("Hamza Qureshi", "hamza@civicconnect.test", None),
    ("Zainab Hussain", "zainab@civicconnect.test", "+92 300 0000007"),
    ("Ali Haider", "ali@civicconnect.test", "+92 300 0000008"),
    ("Mariam Baig", "mariam@civicconnect.test", None),
    ("Imran Shah", "imran@civicconnect.test", "+92 300 0000010"),
]
STAFF_NAMES = [
    "Kashif Iqbal", "Nadia Farooq", "Tariq Mehmood", "Rabia Aslam", "Faisal Javed", "Hina Akhtar",
    "Shahid Nawaz", "Saima Rafiq", "Adnan Butt", "Erum Zaidi", "Junaid Mirza", "Lubna Sheikh",
    "Waqas Anwar", "Amna Tariq", "Danish Kamal", "Sadia Noor", "Owais Rehman", "Mehwish Ali",
]


def _make_placeholder_png(width: int, height: int, base: tuple[int, int, int], accent: tuple[int, int, int]) -> bytes:
    """Generates a valid PNG image using stdlib zlib (zero external image files)."""
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        shade = 1.0 - (y / height) * 0.25
        for x in range(width):
            stripe = ((x + y) >> 4) % 2 == 0 and y > height * 0.55
            r, g, b = accent if stripe else base
            raw.extend((int(r * shade), int(g * shade), int(b * shade)))

    def chunk(ctype: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw))) + chunk(b"IEND", b"")


def seed_database(db_path: Path | str | None = None, complaint_count: int = 120) -> dict[str, int]:
    """Wipes and seeds the SQLite database with deterministic fictional demo data."""
    target_path = Path(db_path) if db_path else DB_PATH
    init_db(target_path)
    conn = get_connection(target_path)
    rng = random.Random(20261207)
    now_dt = datetime.now(timezone.utc)

    try:
        for tbl in (
            "audit_logs", "notifications", "escalations", "feedback", "work_updates",
            "complaint_attachments", "status_history", "assignments", "complaints",
            "employees", "password_reset_tokens", "users", "categories", "departments", "settings",
        ):
            conn.execute(f"DELETE FROM {tbl}")

        now_iso = format_iso(now_dt)
        for k, v in SETTING_DEFAULTS.items():
            conn.execute("INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)", (k, v, now_iso))

        # Single fast PBKDF2 hash computed once for demo accounts (Password123!)
        demo_pw_hash = hash_password("Password123!")

        dept_ids: dict[str, str] = {}
        for key, name, desc, contact in DEPARTMENTS:
            did = new_id()
            dept_ids[key] = did
            conn.execute(
                "INSERT INTO departments (id, name, description, contact_details, is_active, created_at) VALUES (?, ?, ?, ?, 1, ?)",
                (did, name, desc, contact, now_iso),
            )

        cats = []
        for c in CATEGORIES:
            cid = new_id()
            conn.execute(
                """
                INSERT INTO categories (id, name, description, department_id, default_priority, sla_days, requires_evidence, keywords, is_active, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (cid, c["name"], c["description"], dept_ids[c["dept"]], c["priority"], c["sla"], 1 if c["evidence"] else 0, c["keywords"], now_iso),
            )
            cats.append({**c, "id": cid, "dept_id": dept_ids[c["dept"]]})

        # Users
        super_admin_id = new_id()
        conn.execute(
            "INSERT INTO users (id, full_name, email, password_hash, role, is_active, created_at, updated_at) VALUES (?, ?, ?, ?, 'SUPER_ADMIN', 1, ?, ?)",
            (super_admin_id, "Sara Admin (Demo)", "admin@civicconnect.test", demo_pw_hash, format_iso(now_dt - timedelta(days=200)), now_iso),
        )
        monitor_id = new_id()
        conn.execute(
            "INSERT INTO users (id, full_name, email, password_hash, role, is_active, created_at, updated_at) VALUES (?, ?, ?, ?, 'MONITOR', 1, ?, ?)",
            (monitor_id, "Omar Monitor (Demo)", "monitor@civicconnect.test", demo_pw_hash, format_iso(now_dt - timedelta(days=200)), now_iso),
        )

        staff_idx = 0
        dept_admin_uid: dict[str, str] = {}
        dept_employees: dict[str, list[tuple[str, str]]] = {}
        for d_key, _, _, _ in DEPARTMENTS:
            da_uid = new_id()
            da_phone = f"+92 21 0000{101 + staff_idx}"
            conn.execute(
                """
                INSERT INTO users (id, full_name, email, phone_encrypted, phone_masked, password_hash, role, is_active, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, 'DEPT_ADMIN', 1, ?, ?)
                """,
                (da_uid, STAFF_NAMES[staff_idx], f"{d_key}.admin@civicconnect.test", encrypt_text(da_phone, "user_phone"), mask_phone(da_phone), demo_pw_hash, format_iso(now_dt - timedelta(days=195)), now_iso),
            )
            conn.execute(
                "INSERT INTO employees (id, user_id, department_id, job_title, is_active, created_at) VALUES (?, ?, ?, 'Department Administrator', 1, ?)",
                (new_id(), da_uid, dept_ids[d_key], now_iso),
            )
            staff_idx += 1
            dept_admin_uid[d_key] = da_uid
            dept_employees[d_key] = []

            for i in (1, 2):
                eu_id = new_id()
                ee_id = new_id()
                ephone = f"+92 300 1000{101 + staff_idx}"
                conn.execute(
                    """
                    INSERT INTO users (id, full_name, email, phone_encrypted, phone_masked, password_hash, role, is_active, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, 'EMPLOYEE', 1, ?, ?)
                    """,
                    (eu_id, STAFF_NAMES[staff_idx], f"{d_key}.field{i}@civicconnect.test", encrypt_text(ephone, "user_phone"), mask_phone(ephone), demo_pw_hash, format_iso(now_dt - timedelta(days=190)), now_iso),
                )
                conn.execute(
                    "INSERT INTO employees (id, user_id, department_id, job_title, is_active, created_at) VALUES (?, ?, ?, ?, 1, ?)",
                    (ee_id, eu_id, dept_ids[d_key], "Senior Field Technician" if i == 1 else "Field Technician", now_iso),
                )
                staff_idx += 1
                dept_employees[d_key].append((ee_id, eu_id))

        citizen_ids: list[str] = []
        for idx, (cname, cemail, cphone) in enumerate(CITIZENS):
            cuid = new_id()
            conn.execute(
                """
                INSERT INTO users (id, full_name, email, phone_encrypted, phone_masked, password_hash, role, is_active, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, 'CITIZEN', 1, ?, ?)
                """,
                (cuid, cname, cemail, encrypt_text(cphone, "user_phone") if cphone else None, mask_phone(cphone) if cphone else None, demo_pw_hash, format_iso(now_dt - timedelta(days=185 - idx * 3)), now_iso),
            )
            citizen_ids.append(cuid)

        # Simulated Complaints & Chronological Audit Events
        audit_events: list[tuple[str, str | None, str, str, str | None, dict | str | None]] = []
        order = ["SUBMITTED", "UNDER_REVIEW", "ASSIGNED", "IN_PROGRESS", "RESOLVED", "CLOSED", "REOPENED"]

        def reach(target_st: str, check_st: str) -> bool:
            eff = "UNDER_REVIEW" if target_st in ("REJECTED", "NEEDS_INFO") else target_st
            return order.index(eff) >= order.index(check_st)

        used_codes: set[str] = set()
        for i in range(complaint_count):
            age_days = (rng.random() ** 1.35) * 180.0
            t0 = now_dt - timedelta(days=age_days, hours=rng.uniform(0, 8))
            cit_id = citizen_ids[0] if i % 4 == 0 else rng.choice(citizen_ids)
            cat = rng.choice(cats)
            area = rng.choice(AREAS)
            has_coords = rng.random() < 0.85
            lat = area["lat"] + rng.uniform(-0.012, 0.012) if has_coords else None
            lng = area["lng"] + rng.uniform(-0.012, 0.012) if has_coords else None
            title = rng.choice(cat["titles"])
            urgent = bool(re.search(r"live wire|manhole|sewage overflow|burst", title, re.I))
            priority = ("URGENT" if rng.random() < 0.5 else "HIGH") if urgent else cat["priority"]
            admin_uid = dept_admin_uid[cat["dept"]]
            emp_id, emp_uid = rng.choice(dept_employees[cat["dept"]])
            sla_days = max(1, round(cat["sla"] * PRIORITY_SLA_FACTOR[priority]))
            due_dt = t0 + timedelta(days=sla_days)

            r = rng.random()
            if r < 0.07:
                target = "REJECTED"
            elif r < 0.10 and age_days < 40:
                target = "NEEDS_INFO"
            elif r < 0.13 and age_days > 20:
                target = "REOPENED"
            elif age_days < 2:
                target = rng.choice(["SUBMITTED", "SUBMITTED", "UNDER_REVIEW", "ASSIGNED"])
            elif age_days < 10:
                target = rng.choice(["UNDER_REVIEW", "ASSIGNED", "IN_PROGRESS", "IN_PROGRESS", "RESOLVED", "CLOSED"])
            elif age_days < 25:
                target = rng.choice(["IN_PROGRESS", "RESOLVED", "CLOSED", "CLOSED", "CLOSED", "ASSIGNED"])
            else:
                target = "CLOSED" if rng.random() < 0.93 else rng.choice(["IN_PROGRESS", "ASSIGNED"])

            code = generate_tracking_code()
            while code in used_codes:
                code = generate_tracking_code()
            used_codes.add(code)
            cid = new_id()
            t0_iso = format_iso(t0)

            conn.execute(
                """
                INSERT INTO complaints (
                    id, tracking_code, citizen_id, category_id, department_id, title, description,
                    address_text, area, latitude, longitude, priority, status, created_at, updated_at, due_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'SUBMITTED', ?, ?, ?)
                """,
                (
                    cid, code, cit_id, cat["id"], cat["dept_id"], title, f"{title}. {rng.choice(DESCRIPTIONS)}",
                    f"{rng.choice(STREETS)}, {area['name']}", area["name"], lat, lng, priority, t0_iso, t0_iso, format_iso(due_dt),
                ),
            )
            conn.execute(
                "INSERT INTO status_history (id, complaint_id, old_status, new_status, changed_by_id, reason, changed_at) VALUES (?, ?, NULL, 'SUBMITTED', ?, 'Complaint submitted by citizen', ?)",
                (new_id(), cid, cit_id, t0_iso),
            )
            audit_events.append((t0_iso, cit_id, "COMPLAINT_SUBMITTED", "Complaint", cid, {"category": cat["name"]}))

            status = "SUBMITTED"
            t_cur = t0
            rejection_reason = None
            info_request = None
            resolved_at = None
            closed_at = None
            reopen_count = 0
            slowness = rng.uniform(1.3, 2.5) if rng.random() < 0.25 else rng.uniform(0.4, 1.0)

            def step(to_st: str, actor: str, reason: str | None, delta_hours: float) -> bool:
                nonlocal status, t_cur
                nxt = min(t_cur + timedelta(hours=delta_hours), now_dt - timedelta(minutes=5))
                if nxt <= t_cur:
                    return False
                t_cur = nxt
                iso = format_iso(t_cur)
                conn.execute(
                    "INSERT INTO status_history (id, complaint_id, old_status, new_status, changed_by_id, reason, changed_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (new_id(), cid, status, to_st, actor, reason, iso),
                )
                audit_events.append((iso, actor, "STATUS_CHANGE", "Complaint", cid, {"from": status, "to": to_st}))
                status = to_st
                return True

            ok = True
            if target != "SUBMITTED":
                ok = step("UNDER_REVIEW", admin_uid, "Review started", rng.uniform(1, 20))

            if ok and target == "REJECTED":
                rej = rng.choice([
                    "This location is private property and outside municipal responsibility.",
                    "Duplicate of an existing complaint already being handled.",
                    "Not enough detail to locate the problem and no response to our request.",
                ])
                if step("REJECTED", admin_uid, rej, rng.uniform(2, 24)):
                    rejection_reason = rej
            elif ok and target == "NEEDS_INFO":
                req = "Please share the nearest landmark or house number so the team can find the exact spot."
                if step("NEEDS_INFO", admin_uid, req, rng.uniform(2, 24)):
                    info_request = req
            elif ok and reach(target, "ASSIGNED"):
                if step("ASSIGNED", admin_uid, f"Assigned to field employee · priority {priority}", rng.uniform(1, 18)):
                    aid = new_id()
                    conn.execute(
                        "INSERT INTO assignments (id, complaint_id, employee_id, assigned_by_id, assigned_at, notes) VALUES (?, ?, ?, ?, ?, ?)",
                        (aid, cid, emp_id, admin_uid, format_iso(t_cur), "Please prioritise, residents affected." if rng.random() < 0.4 else None),
                    )
                    if reach(target, "IN_PROGRESS") and step("IN_PROGRESS", emp_uid, "Task accepted; work started", rng.uniform(2, 30)):
                        for _ in range(rng.randint(0, 2)):
                            ut = min(t_cur + timedelta(days=sla_days * 0.2 * slowness), now_dt - timedelta(hours=1))
                            if ut <= t_cur:
                                break
                            t_cur = ut
                            conn.execute(
                                "INSERT INTO work_updates (id, complaint_id, employee_id, progress_note, is_resolution, created_at) VALUES (?, ?, ?, ?, 0, ?)",
                                (new_id(), cid, emp_id, rng.choice(WORK_NOTES), format_iso(t_cur)),
                            )
                        if reach(target, "RESOLVED") and step("RESOLVED", emp_uid, f"Work completed: {rng.choice(RESOLUTION_NOTES)}", sla_days * 24 * 0.6 * slowness):
                            resolved_at = format_iso(t_cur)
                            att_id = None
                            if cat["evidence"] or rng.random() < 0.25:
                                png = _make_placeholder_png(160, 100, (rng.randint(80, 160), rng.randint(110, 170), rng.randint(130, 190)), (230, 200, 60))
                                saved = save_encrypted_image(png, f"evidence-{i}.png")
                                att_id = new_id()
                                conn.execute(
                                    """
                                    INSERT INTO complaint_attachments (id, complaint_id, file_path, file_type, original_name, size_bytes, kind, is_encrypted, uploaded_by_id, created_at)
                                    VALUES (?, ?, ?, ?, ?, ?, 'WORK_EVIDENCE', 1, ?, ?)
                                    """,
                                    (att_id, cid, saved.file_path, saved.file_type, saved.original_name, saved.size_bytes, emp_uid, resolved_at),
                                )
                            conn.execute(
                                "INSERT INTO work_updates (id, complaint_id, employee_id, progress_note, is_resolution, attachment_id, created_at) VALUES (?, ?, ?, ?, 1, ?, ?)",
                                (new_id(), cid, emp_id, rng.choice(RESOLUTION_NOTES), att_id, resolved_at),
                            )
                            if reach(target, "CLOSED") and step("CLOSED", admin_uid, "Resolution verified", rng.uniform(3, 40)):
                                closed_at = format_iso(t_cur)
                                conn.execute("UPDATE assignments SET unassigned_at = ? WHERE id = ?", (closed_at, aid))
                                if target == "REOPENED" and step("REOPENED", cit_id, "The problem has come back after a few days.", rng.uniform(24, 144)):
                                    reopen_count = 1
                                    closed_at = None
                                    resolved_at = None
                                    due_dt = t_cur + timedelta(days=sla_days)
                                elif rng.random() < 0.72:
                                    rating = rng.choice([1, 2, 3, 3, 4] if slowness > 1.2 else [3, 4, 4, 5, 5, 5])
                                    ft = min(t_cur + timedelta(hours=rng.uniform(2, 72)), now_dt - timedelta(minutes=1))
                                    conn.execute(
                                        "INSERT INTO feedback (id, complaint_id, citizen_id, rating, comment, cycle, created_at) VALUES (?, ?, ?, ?, ?, 0, ?)",
                                        (new_id(), cid, cit_id, rating, rng.choice(FEEDBACK_COMMENTS[rating]) if rng.random() < 0.75 else None, format_iso(ft)),
                                    )

            conn.execute(
                """
                UPDATE complaints
                SET status = ?, rejection_reason = ?, info_request = ?, reopen_count = ?,
                    resolved_at = ?, closed_at = ?, due_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (status, rejection_reason, info_request, reopen_count, resolved_at, closed_at, format_iso(due_dt), format_iso(t_cur), cid),
            )

        # Insert audit logs in chronological order so hash chain is strictly monotonic
        audit_events.append((format_iso(now_dt - timedelta(days=170)), super_admin_id, "SETTINGS_UPDATED", "Setting", None, SETTING_DEFAULTS))
        audit_events.append((format_iso(now_dt - timedelta(days=2)), monitor_id, "LOGIN", "User", monitor_id, None))
        audit_events.sort(key=lambda x: x[0])

        for ts, actor_id, action, etype, eid, details in audit_events:
            append_audit(conn, actor_id, action, etype, eid, details, created_at=ts)

        conn.commit()
        escalated = run_sla_check(conn, actor_user_id=None)

        return {
            "departments": len(DEPARTMENTS),
            "categories": len(CATEGORIES),
            "users": 2 + len(DEPARTMENTS) * 3 + len(CITIZENS),
            "complaints": complaint_count,
            "audit_logs": len(audit_events) + escalated,
            "escalations": escalated,
        }
    finally:
        conn.close()
