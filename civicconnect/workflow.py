"""Complaint lifecycle state machine (server-enforced transitions x roles)."""

from __future__ import annotations

TRANSITIONS: dict[str, list[dict]] = {
    "SUBMITTED": [
        {"to": "UNDER_REVIEW", "roles": ["DEPT_ADMIN", "SUPER_ADMIN"], "action": "Start review"},
        {"to": "NEEDS_INFO", "roles": ["DEPT_ADMIN", "SUPER_ADMIN"], "action": "Request information"},
        {"to": "REJECTED", "roles": ["DEPT_ADMIN", "SUPER_ADMIN"], "action": "Reject"},
        {"to": "ASSIGNED", "roles": ["DEPT_ADMIN", "SUPER_ADMIN"], "action": "Assign"},
    ],
    "UNDER_REVIEW": [
        {"to": "NEEDS_INFO", "roles": ["DEPT_ADMIN", "SUPER_ADMIN"], "action": "Request information"},
        {"to": "REJECTED", "roles": ["DEPT_ADMIN", "SUPER_ADMIN"], "action": "Reject"},
        {"to": "ASSIGNED", "roles": ["DEPT_ADMIN", "SUPER_ADMIN"], "action": "Assign"},
    ],
    "NEEDS_INFO": [
        {"to": "UNDER_REVIEW", "roles": ["CITIZEN", "DEPT_ADMIN", "SUPER_ADMIN"], "action": "Provide information"},
        {"to": "REJECTED", "roles": ["DEPT_ADMIN", "SUPER_ADMIN"], "action": "Reject"},
    ],
    "REJECTED": [],
    "ASSIGNED": [
        {"to": "IN_PROGRESS", "roles": ["EMPLOYEE"], "action": "Accept & start work"},
        {"to": "UNDER_REVIEW", "roles": ["EMPLOYEE", "DEPT_ADMIN", "SUPER_ADMIN"], "action": "Flag / return to review"},
        {"to": "ASSIGNED", "roles": ["DEPT_ADMIN", "SUPER_ADMIN"], "action": "Reassign"},
    ],
    "IN_PROGRESS": [
        {"to": "RESOLVED", "roles": ["EMPLOYEE"], "action": "Submit for verification"},
        {"to": "UNDER_REVIEW", "roles": ["EMPLOYEE", "DEPT_ADMIN", "SUPER_ADMIN"], "action": "Flag / return to review"},
        {"to": "ASSIGNED", "roles": ["DEPT_ADMIN", "SUPER_ADMIN"], "action": "Reassign"},
    ],
    "RESOLVED": [
        {"to": "CLOSED", "roles": ["DEPT_ADMIN", "SUPER_ADMIN"], "action": "Verify & close"},
        {"to": "IN_PROGRESS", "roles": ["DEPT_ADMIN", "SUPER_ADMIN"], "action": "Return for more work"},
    ],
    "CLOSED": [
        {"to": "REOPENED", "roles": ["CITIZEN"], "action": "Request reopening"},
    ],
    "REOPENED": [
        {"to": "UNDER_REVIEW", "roles": ["DEPT_ADMIN", "SUPER_ADMIN"], "action": "Start review"},
        {"to": "ASSIGNED", "roles": ["DEPT_ADMIN", "SUPER_ADMIN"], "action": "Assign"},
        {"to": "REJECTED", "roles": ["DEPT_ADMIN", "SUPER_ADMIN"], "action": "Reject"},
    ],
}


def can_transition(current_status: str, target_status: str, role: str) -> bool:
    """Returns True only if `role` is authorized to move `current_status` -> `target_status`."""
    for item in TRANSITIONS.get(current_status, []):
        if item["to"] == target_status and role in item["roles"]:
            return True
    return False


def allowed_transitions(current_status: str, role: str) -> list[dict]:
    """Lists all transitions permitted from `current_status` for `role`."""
    return [t for t in TRANSITIONS.get(current_status, []) if role in t["roles"]]
