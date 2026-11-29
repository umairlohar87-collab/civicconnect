import { cache } from "react";
import { redirect } from "next/navigation";
import { db } from "./db";
import { getSessionUserId } from "./session";
import type { Role } from "./constants";

export type CurrentUser = {
  id: string;
  fullName: string;
  email: string;
  phone: string | null;
  role: Role;
  /** Department of a DEPT_ADMIN or EMPLOYEE (via their Employee profile). */
  departmentId: string | null;
  departmentName: string | null;
  employeeId: string | null;
};

/** Loads the signed-in user once per request. Inactive users are treated as signed out. */
export const getCurrentUser = cache(async (): Promise<CurrentUser | null> => {
  const userId = await getSessionUserId();
  if (!userId) return null;
  const user = await db.user.findUnique({
    where: { id: userId },
    include: { employee: { include: { department: true } } },
  });
  if (!user || !user.isActive) return null;
  return {
    id: user.id,
    fullName: user.fullName,
    email: user.email,
    phone: user.phone,
    role: user.role as Role,
    departmentId: user.employee?.isActive ? user.employee.departmentId : null,
    departmentName: user.employee?.isActive ? user.employee.department.name : null,
    employeeId: user.employee?.isActive ? user.employee.id : null,
  };
});

/**
 * Server-side guard used by every protected page and Server Action.
 * Hiding a button is not sufficient — this is the real check.
 */
export async function requireUser(roles?: Role[]): Promise<CurrentUser> {
  const user = await getCurrentUser();
  if (!user) redirect("/login");
  if (roles && !roles.includes(user.role)) redirect("/forbidden");
  return user;
}
