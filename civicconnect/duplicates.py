"""Duplicate complaint detection via Haversine geospatial distance & token overlap."""

from __future__ import annotations

import math
import re
import sqlite3
from datetime import datetime, timedelta, timezone

from .constants import FINAL_STATUSES


def haversine_meters(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Computes great-circle distance in meters between two WGS84 points."""
    r = 6_371_000.0
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    h = (
        math.sin(d_lat / 2.0) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lng / 2.0) ** 2
    )
    return 2.0 * r * math.asin(math.sqrt(h))


def _tokens(text: str) -> set[str]:
    return {w for w in re.split(r"[^a-z0-9]+", text.lower()) if len(w) > 3}


def title_similarity(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / min(len(ta), len(tb))


def get_number_setting(conn: sqlite3.Connection, key: str, default: float) -> float:
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    if not row:
        return default
    try:
        return float(row["value"])
    except ValueError:
        return default


def find_possible_duplicate(
    conn: sqlite3.Connection,
    category_id: str,
    area: str,
    title: str,
    latitude: float | None,
    longitude: float | None,
) -> str | None:
    """Flags a possible duplicate complaint ID for staff review (never auto-merges)."""
    radius = get_number_setting(conn, "duplicateRadiusMeters", 300.0)
    window_days = get_number_setting(conn, "duplicateWindowDays", 14.0)
    since_iso = (datetime.now(timezone.utc) - timedelta(days=window_days)).strftime("%Y-%m-%dT%H:%M:%S")
    placeholders = ",".join("?" for _ in FINAL_STATUSES)
    rows = conn.execute(
        f"""
        SELECT id, area, title, latitude, longitude
        FROM complaints
        WHERE category_id = ?
          AND created_at >= ?
          AND status NOT IN ({placeholders})
        ORDER BY created_at DESC
        LIMIT 100
        """,
        [category_id, since_iso, *FINAL_STATUSES],
    ).fetchall()

    for r in rows:
        if latitude is not None and longitude is not None and r["latitude"] is not None and r["longitude"] is not None:
            if haversine_meters(latitude, longitude, r["latitude"], r["longitude"]) <= radius:
                return r["id"]
        elif r["area"] == area and title_similarity(r["title"], title) >= 0.5:
            return r["id"]
    return None
