// Role-based record scoping. Every complaint query for a signed-in user is
// filtered through `complaintScope`, and every single-record access goes
// through `canViewComplaint`.

import type { Prisma } from "@prisma/client";
import type { CurrentUser } from "./auth";

export function complaintScope(user: CurrentUser): Prisma.ComplaintWhereInput {
  switch (user.role) {
    case "CITIZEN":
      return { citizenId: user.id };
    case "DEPT_ADMIN":
      return { departmentId: user.departmentId ?? "__none__" };
    case "EMPLOYEE":
      return { assignments: { some: { employeeId: user.employeeId ?? "__none__" } } };
    case "SUPER_ADMIN":
    case "MONITOR":
      return {};
    default:
      return { id: "__none__" };
  }
}

export function canViewComplaint(
  user: CurrentUser,
  complaint: { citizenId: string; departmentId: string; assignments: { employeeId: string }[] },
): boolean {
  switch (user.role) {
    case "CITIZEN":
      return complaint.citizenId === user.id;
    case "DEPT_ADMIN":
      return !!user.departmentId && complaint.departmentId === user.departmentId;
    case "EMPLOYEE":
      return !!user.employeeId && complaint.assignments.some((a) => a.employeeId === user.employeeId);
    case "SUPER_ADMIN":
    case "MONITOR":
      return true;
    default:
      return false;
  }
}

/** Can this user manage (review/assign/verify) complaints of the given department? */
export function canManageDepartment(user: CurrentUser, departmentId: string): boolean {
  if (user.role === "SUPER_ADMIN") return true;
  return user.role === "DEPT_ADMIN" && user.departmentId === departmentId;
}

export const MANAGEMENT_ROLES = ["SUPER_ADMIN", "DEPT_ADMIN", "MONITOR"] as const;
export const STAFF_ROLES = ["SUPER_ADMIN", "DEPT_ADMIN", "MONITOR", "EMPLOYEE"] as const;
