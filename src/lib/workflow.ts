// Complaint lifecycle state machine (Section 6 of the plan).
// Every status change in the app goes through `canTransition`, so invalid
// transitions are rejected server-side regardless of what the UI shows.

import type { Role, Status } from "./constants";

type Transition = { to: Status; roles: Role[]; action: string };

export const TRANSITIONS: Record<Status, Transition[]> = {
  SUBMITTED: [
    { to: "UNDER_REVIEW", roles: ["DEPT_ADMIN", "SUPER_ADMIN"], action: "Start review" },
    { to: "NEEDS_INFO", roles: ["DEPT_ADMIN", "SUPER_ADMIN"], action: "Request information" },
    { to: "REJECTED", roles: ["DEPT_ADMIN", "SUPER_ADMIN"], action: "Reject" },
    { to: "ASSIGNED", roles: ["DEPT_ADMIN", "SUPER_ADMIN"], action: "Assign" },
  ],
  UNDER_REVIEW: [
    { to: "NEEDS_INFO", roles: ["DEPT_ADMIN", "SUPER_ADMIN"], action: "Request information" },
    { to: "REJECTED", roles: ["DEPT_ADMIN", "SUPER_ADMIN"], action: "Reject" },
    { to: "ASSIGNED", roles: ["DEPT_ADMIN", "SUPER_ADMIN"], action: "Assign" },
  ],
  NEEDS_INFO: [
    // Citizen supplies the missing details -> back to review queue.
    { to: "UNDER_REVIEW", roles: ["CITIZEN", "DEPT_ADMIN", "SUPER_ADMIN"], action: "Provide information" },
    { to: "REJECTED", roles: ["DEPT_ADMIN", "SUPER_ADMIN"], action: "Reject" },
  ],
  REJECTED: [],
  ASSIGNED: [
    { to: "IN_PROGRESS", roles: ["EMPLOYEE"], action: "Accept & start work" },
    // Employee flags task (wrong dept / cannot perform) -> back to admin.
    { to: "UNDER_REVIEW", roles: ["EMPLOYEE", "DEPT_ADMIN", "SUPER_ADMIN"], action: "Flag / return to review" },
    { to: "ASSIGNED", roles: ["DEPT_ADMIN", "SUPER_ADMIN"], action: "Reassign" },
  ],
  IN_PROGRESS: [
    { to: "RESOLVED", roles: ["EMPLOYEE"], action: "Submit for verification" },
    { to: "UNDER_REVIEW", roles: ["EMPLOYEE", "DEPT_ADMIN", "SUPER_ADMIN"], action: "Flag / return to review" },
    { to: "ASSIGNED", roles: ["DEPT_ADMIN", "SUPER_ADMIN"], action: "Reassign" },
  ],
  RESOLVED: [
    { to: "CLOSED", roles: ["DEPT_ADMIN", "SUPER_ADMIN"], action: "Verify & close" },
    { to: "IN_PROGRESS", roles: ["DEPT_ADMIN", "SUPER_ADMIN"], action: "Return for more work" },
  ],
  CLOSED: [{ to: "REOPENED", roles: ["CITIZEN"], action: "Request reopening" }],
  REOPENED: [
    { to: "UNDER_REVIEW", roles: ["DEPT_ADMIN", "SUPER_ADMIN"], action: "Start review" },
    { to: "ASSIGNED", roles: ["DEPT_ADMIN", "SUPER_ADMIN"], action: "Assign" },
    { to: "REJECTED", roles: ["DEPT_ADMIN", "SUPER_ADMIN"], action: "Reject" },
  ],
};

export function canTransition(from: string, to: Status, role: Role): boolean {
  const list = TRANSITIONS[from as Status];
  if (!list) return false;
  return list.some((t) => t.to === to && t.roles.includes(role));
}

export function allowedTransitions(from: string, role: Role): Transition[] {
  return (TRANSITIONS[from as Status] ?? []).filter((t) => t.roles.includes(role));
}
