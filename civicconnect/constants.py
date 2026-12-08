"""Shared enumerations, labels, SLA multipliers, and fictional demo regions."""

ROLES = ("CITIZEN", "SUPER_ADMIN", "DEPT_ADMIN", "EMPLOYEE", "MONITOR")

ROLE_LABELS = {
    "CITIZEN": "Citizen",
    "SUPER_ADMIN": "Super Administrator",
    "DEPT_ADMIN": "Department Administrator",
    "EMPLOYEE": "Field Employee",
    "MONITOR": "Monitoring Officer",
}

STATUSES = (
    "SUBMITTED",
    "UNDER_REVIEW",
    "NEEDS_INFO",
    "REJECTED",
    "ASSIGNED",
    "IN_PROGRESS",
    "RESOLVED",
    "CLOSED",
    "REOPENED",
)

STATUS_LABELS = {
    "SUBMITTED": "Submitted",
    "UNDER_REVIEW": "Under Review",
    "NEEDS_INFO": "Needs Information",
    "REJECTED": "Rejected",
    "ASSIGNED": "Assigned",
    "IN_PROGRESS": "In Progress",
    "RESOLVED": "Resolved – Awaiting Verification",
    "CLOSED": "Closed",
    "REOPENED": "Reopened",
}

STATUS_SHORT = {
    **STATUS_LABELS,
    "RESOLVED": "Resolved",
}

STATUS_BADGE_COLORS = {
    "SUBMITTED": ("#f1f5f9", "#1e293b", "#cbd5e1"),
    "UNDER_REVIEW": ("#eff6ff", "#1e40af", "#93c5fd"),
    "NEEDS_INFO": ("#fffbeb", "#92400e", "#fcd34d"),
    "REJECTED": ("#fef2f2", "#991b1b", "#fca5a5"),
    "ASSIGNED": ("#eef2ff", "#3730a3", "#a5b4fc"),
    "IN_PROGRESS": ("#f5f3ff", "#5b21b6", "#c4b5fd"),
    "RESOLVED": ("#f0fdfa", "#115e59", "#5eead4"),
    "CLOSED": ("#ecfdf5", "#065f46", "#6ee7b7"),
    "REOPENED": ("#fff7ed", "#9a3412", "#fdba74"),
}

OPEN_STATUSES = (
    "SUBMITTED",
    "UNDER_REVIEW",
    "NEEDS_INFO",
    "ASSIGNED",
    "IN_PROGRESS",
    "RESOLVED",
    "REOPENED",
)

FINAL_STATUSES = ("CLOSED", "REJECTED")

PRIORITIES = ("LOW", "MEDIUM", "HIGH", "URGENT")

PRIORITY_LABELS = {
    "LOW": "Low",
    "MEDIUM": "Medium",
    "HIGH": "High",
    "URGENT": "Urgent",
}

PRIORITY_BADGE_COLORS = {
    "LOW": ("#f8fafc", "#334155", "#cbd5e1"),
    "MEDIUM": ("#f0f9ff", "#075985", "#7dd3fc"),
    "HIGH": ("#fffbeb", "#92400e", "#fcd34d"),
    "URGENT": ("#fef2f2", "#991b1b", "#fca5a5"),
}

PRIORITY_SLA_FACTOR = {
    "LOW": 1.5,
    "MEDIUM": 1.0,
    "HIGH": 0.5,
    "URGENT": 0.25,
}

AREAS = [
    {"name": "Gulshan-e-Iqbal", "lat": 24.9204, "lng": 67.0932},
    {"name": "Clifton", "lat": 24.8138, "lng": 67.0300},
    {"name": "Saddar", "lat": 24.8556, "lng": 67.0256},
    {"name": "North Nazimabad", "lat": 24.9420, "lng": 67.0375},
    {"name": "Korangi", "lat": 24.8302, "lng": 67.1311},
    {"name": "Malir", "lat": 24.8936, "lng": 67.2017},
    {"name": "Lyari", "lat": 24.8697, "lng": 66.9936},
    {"name": "Orangi Town", "lat": 24.9506, "lng": 66.9988},
    {"name": "Gulistan-e-Jauhar", "lat": 24.9137, "lng": 67.1327},
    {"name": "PECHS", "lat": 24.8697, "lng": 67.0626},
    {"name": "Defence (DHA)", "lat": 24.8000, "lng": 67.0650},
    {"name": "Federal B. Area", "lat": 24.9361, "lng": 67.0726},
]
AREA_NAMES = [a["name"] for a in AREAS]
AREA_COORDS = {a["name"]: (a["lat"], a["lng"]) for a in AREAS}
MAP_CENTER = (24.8846, 67.0700)

SETTING_DEFAULTS = {
    "reopenWindowDays": "14",
    "duplicateRadiusMeters": "300",
    "duplicateWindowDays": "14",
    "maxUploadMB": "5",
    "overdueBasis": "calendar",
}

ALLOWED_IMAGE_TYPES = ("image/jpeg", "image/png", "image/webp")
EXT_FOR_MIME = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}

MANAGEMENT_ROLES = ("SUPER_ADMIN", "DEPT_ADMIN", "MONITOR")
STAFF_ROLES = ("SUPER_ADMIN", "DEPT_ADMIN", "MONITOR", "EMPLOYEE")
