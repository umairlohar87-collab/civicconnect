// Shared enumerations and labels. Stored as strings in the DB (portable across
// SQLite / PostgreSQL) and validated here + with Zod at every write.

export const ROLES = ["CITIZEN", "SUPER_ADMIN", "DEPT_ADMIN", "EMPLOYEE", "MONITOR"] as const;
export type Role = (typeof ROLES)[number];

export const ROLE_LABELS: Record<Role, string> = {
  CITIZEN: "Citizen",
  SUPER_ADMIN: "Super Administrator",
  DEPT_ADMIN: "Department Administrator",
  EMPLOYEE: "Field Employee",
  MONITOR: "Monitoring Officer",
};

export const ROLE_HOME: Record<Role, string> = {
  CITIZEN: "/citizen",
  SUPER_ADMIN: "/admin",
  DEPT_ADMIN: "/department",
  EMPLOYEE: "/employee",
  MONITOR: "/monitor",
};

export const STATUSES = [
  "SUBMITTED",
  "UNDER_REVIEW",
  "NEEDS_INFO",
  "REJECTED",
  "ASSIGNED",
  "IN_PROGRESS",
  "RESOLVED",
  "CLOSED",
  "REOPENED",
] as const;
export type Status = (typeof STATUSES)[number];

export const STATUS_LABELS: Record<Status, string> = {
  SUBMITTED: "Submitted",
  UNDER_REVIEW: "Under Review",
  NEEDS_INFO: "Needs Information",
  REJECTED: "Rejected",
  ASSIGNED: "Assigned",
  IN_PROGRESS: "In Progress",
  RESOLVED: "Resolved – Awaiting Verification",
  CLOSED: "Closed",
  REOPENED: "Reopened",
};

export const STATUS_SHORT: Record<Status, string> = {
  ...STATUS_LABELS,
  RESOLVED: "Resolved",
};

export const STATUS_COLORS: Record<Status, string> = {
  SUBMITTED: "bg-slate-100 text-slate-800 ring-slate-300",
  UNDER_REVIEW: "bg-blue-50 text-blue-800 ring-blue-300",
  NEEDS_INFO: "bg-amber-50 text-amber-800 ring-amber-300",
  REJECTED: "bg-red-50 text-red-800 ring-red-300",
  ASSIGNED: "bg-indigo-50 text-indigo-800 ring-indigo-300",
  IN_PROGRESS: "bg-violet-50 text-violet-800 ring-violet-300",
  RESOLVED: "bg-teal-50 text-teal-800 ring-teal-300",
  CLOSED: "bg-emerald-50 text-emerald-800 ring-emerald-300",
  REOPENED: "bg-orange-50 text-orange-800 ring-orange-300",
};

/** Statuses that count as "open" (work still pending somewhere). */
export const OPEN_STATUSES: Status[] = [
  "SUBMITTED",
  "UNDER_REVIEW",
  "NEEDS_INFO",
  "ASSIGNED",
  "IN_PROGRESS",
  "RESOLVED",
  "REOPENED",
];
/** Statuses that are terminal for SLA purposes. */
export const FINAL_STATUSES: Status[] = ["CLOSED", "REJECTED"];

export const PRIORITIES = ["LOW", "MEDIUM", "HIGH", "URGENT"] as const;
export type Priority = (typeof PRIORITIES)[number];
export const PRIORITY_LABELS: Record<Priority, string> = {
  LOW: "Low",
  MEDIUM: "Medium",
  HIGH: "High",
  URGENT: "Urgent",
};
export const PRIORITY_COLORS: Record<Priority, string> = {
  LOW: "bg-slate-50 text-slate-700 ring-slate-300",
  MEDIUM: "bg-sky-50 text-sky-800 ring-sky-300",
  HIGH: "bg-amber-50 text-amber-800 ring-amber-300",
  URGENT: "bg-red-50 text-red-800 ring-red-300",
};
/** Multiplier applied to the category SLA when computing a default due date. */
export const PRIORITY_SLA_FACTOR: Record<Priority, number> = {
  LOW: 1.5,
  MEDIUM: 1,
  HIGH: 0.5,
  URGENT: 0.25,
};

export const EVENT_TYPES = [
  "SUBMITTED",
  "STATUS_CHANGED",
  "ASSIGNED",
  "INFO_REQUESTED",
  "REJECTED",
  "WORK_UPDATE",
  "RESOLVED",
  "VERIFIED",
  "RETURNED",
  "CLOSED",
  "REOPENED",
  "OVERDUE",
  "ESCALATED",
  "FEEDBACK",
  "TASK_FLAGGED",
] as const;
export type EventType = (typeof EVENT_TYPES)[number];

/** Sample Karachi neighbourhoods (fictional demo data) with approx. centres. */
export const AREAS: { name: string; lat: number; lng: number }[] = [
  { name: "Gulshan-e-Iqbal", lat: 24.9204, lng: 67.0932 },
  { name: "Clifton", lat: 24.8138, lng: 67.0300 },
  { name: "Saddar", lat: 24.8556, lng: 67.0256 },
  { name: "North Nazimabad", lat: 24.9420, lng: 67.0375 },
  { name: "Korangi", lat: 24.8302, lng: 67.1311 },
  { name: "Malir", lat: 24.8936, lng: 67.2017 },
  { name: "Lyari", lat: 24.8697, lng: 66.9936 },
  { name: "Orangi Town", lat: 24.9506, lng: 66.9988 },
  { name: "Gulistan-e-Jauhar", lat: 24.9137, lng: 67.1327 },
  { name: "PECHS", lat: 24.8697, lng: 67.0626 },
  { name: "Defence (DHA)", lat: 24.8000, lng: 67.0650 },
  { name: "Federal B. Area", lat: 24.9361, lng: 67.0726 },
];
export const AREA_NAMES = AREAS.map((a) => a.name);
export const MAP_CENTER: [number, number] = [24.8846, 67.0700];

export const SETTING_DEFAULTS = {
  reopenWindowDays: "14",
  duplicateRadiusMeters: "300",
  duplicateWindowDays: "14",
  maxUploadMB: "5",
  /** "calendar" days are used consistently for all overdue calculations. */
  overdueBasis: "calendar",
} as const;
export type SettingKey = keyof typeof SETTING_DEFAULTS;

export const ALLOWED_IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"] as const;
