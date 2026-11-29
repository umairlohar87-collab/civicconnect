"use server";

// Super administrator: departments, categories (routing configuration),
// user accounts and system settings. All changes are audit-logged.

import bcrypt from "bcryptjs";
import { revalidatePath } from "next/cache";
import { Prisma } from "@prisma/client";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { audit } from "@/lib/audit";
import { fail, handleActionError, ok, str, type ActionResult } from "@/lib/action";
import { categorySchema, departmentSchema, fieldErrors, staffUserSchema } from "@/lib/validation";
import { ROLES, SETTING_DEFAULTS, type Role, type SettingKey } from "@/lib/constants";

function uniqueError(e: unknown, what: string): ActionResult | null {
  if (e instanceof Prisma.PrismaClientKnownRequestError && e.code === "P2002") return fail(`A ${what} with that name already exists.`);
  return null;
}

// ---------- Departments ----------

export async function saveDepartmentAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const user = await requireUser(["SUPER_ADMIN"]);
    const parsed = departmentSchema.safeParse(Object.fromEntries(fd));
    if (!parsed.success) return fail(parsed.error.issues[0].message, { fieldErrors: fieldErrors(parsed.error) });
    const id = str(fd, "id");
    const data = {
      name: parsed.data.name,
      description: parsed.data.description ?? null,
      contactDetails: parsed.data.contactDetails ?? null,
    };
    const dept = id ? await db.department.update({ where: { id }, data }) : await db.department.create({ data });
    await audit(user.id, id ? "DEPARTMENT_UPDATED" : "DEPARTMENT_CREATED", "Department", dept.id, { name: dept.name });
    revalidatePath("/admin/departments");
    return ok(id ? "Department updated." : "Department created.");
  } catch (e) {
    return uniqueError(e, "department") ?? handleActionError(e);
  }
}

export async function toggleDepartmentAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const user = await requireUser(["SUPER_ADMIN"]);
    const dept = await db.department.findUnique({ where: { id: str(fd, "id") } });
    if (!dept) return fail("Department not found.");
    if (dept.isActive) {
      const activeCats = await db.category.count({ where: { departmentId: dept.id, isActive: true } });
      if (activeCats > 0) return fail(`Re-map or deactivate its ${activeCats} active categor${activeCats === 1 ? "y" : "ies"} first.`);
    }
    // Soft deactivation keeps historical records intact.
    await db.department.update({ where: { id: dept.id }, data: { isActive: !dept.isActive } });
    await audit(user.id, dept.isActive ? "DEPARTMENT_DEACTIVATED" : "DEPARTMENT_ACTIVATED", "Department", dept.id);
    revalidatePath("/admin/departments");
    return ok(dept.isActive ? "Department deactivated." : "Department activated.");
  } catch (e) {
    return handleActionError(e);
  }
}

// ---------- Categories ----------

export async function saveCategoryAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const user = await requireUser(["SUPER_ADMIN"]);
    const parsed = categorySchema.safeParse(Object.fromEntries(fd));
    if (!parsed.success) return fail(parsed.error.issues[0].message, { fieldErrors: fieldErrors(parsed.error) });
    const dept = await db.department.findFirst({ where: { id: parsed.data.departmentId, isActive: true } });
    if (!dept) return fail("Choose an active department.");
    const id = str(fd, "id");
    const data = {
      name: parsed.data.name,
      description: parsed.data.description ?? null,
      departmentId: parsed.data.departmentId,
      defaultPriority: parsed.data.defaultPriority,
      slaDays: parsed.data.slaDays,
      requiresEvidence: parsed.data.requiresEvidence,
      keywords: parsed.data.keywords ?? "",
    };
    const before = id ? await db.category.findUnique({ where: { id } }) : null;
    const cat = id ? await db.category.update({ where: { id }, data }) : await db.category.create({ data });
    await audit(user.id, id ? "CATEGORY_UPDATED" : "CATEGORY_CREATED", "Category", cat.id, {
      name: cat.name,
      ...(before && before.departmentId !== cat.departmentId ? { routingChanged: { from: before.departmentId, to: cat.departmentId } } : {}),
    });
    revalidatePath("/admin/categories");
    return ok(id ? "Category updated. New complaints will use this routing." : "Category created.");
  } catch (e) {
    return uniqueError(e, "category") ?? handleActionError(e);
  }
}

export async function toggleCategoryAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const user = await requireUser(["SUPER_ADMIN"]);
    const cat = await db.category.findUnique({ where: { id: str(fd, "id") }, include: { department: true } });
    if (!cat) return fail("Category not found.");
    if (!cat.isActive && !cat.department.isActive) return fail("Activate its department first.");
    await db.category.update({ where: { id: cat.id }, data: { isActive: !cat.isActive } });
    await audit(user.id, cat.isActive ? "CATEGORY_DEACTIVATED" : "CATEGORY_ACTIVATED", "Category", cat.id);
    revalidatePath("/admin/categories");
    return ok(cat.isActive ? "Category deactivated." : "Category activated.");
  } catch (e) {
    return handleActionError(e);
  }
}

// ---------- Users ----------

const DEPT_ROLES: Role[] = ["DEPT_ADMIN", "EMPLOYEE"];

export async function createUserAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const admin = await requireUser(["SUPER_ADMIN"]);
    const parsed = staffUserSchema.safeParse(Object.fromEntries(fd));
    if (!parsed.success) return fail(parsed.error.issues[0].message, { fieldErrors: fieldErrors(parsed.error) });
    const d = parsed.data;
    if (DEPT_ROLES.includes(d.role) && (!d.departmentId || !d.jobTitle)) {
      return fail("Department and job title are required for department staff.");
    }
    if (await db.user.findUnique({ where: { email: d.email } })) return fail("An account with this email already exists.");

    const user = await db.user.create({
      data: {
        fullName: d.fullName,
        email: d.email,
        phone: d.phone ?? null,
        role: d.role,
        passwordHash: await bcrypt.hash(d.password, 10),
        employee: DEPT_ROLES.includes(d.role)
          ? { create: { departmentId: d.departmentId!, jobTitle: d.jobTitle! } }
          : undefined,
      },
    });
    await audit(admin.id, "USER_CREATED", "User", user.id, { role: d.role });
    revalidatePath("/admin/users");
    return ok(`Account created for ${d.fullName}.`);
  } catch (e) {
    return handleActionError(e);
  }
}

export async function updateUserAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const admin = await requireUser(["SUPER_ADMIN"]);
    const id = str(fd, "id");
    const target = await db.user.findUnique({ where: { id }, include: { employee: true } });
    if (!target) return fail("User not found.");
    const role = str(fd, "role") as Role;
    if (!ROLES.includes(role)) return fail("Invalid role.");
    const isActive = str(fd, "isActive") === "on";
    if (target.id === admin.id && (role !== "SUPER_ADMIN" || !isActive)) {
      return fail("You cannot remove your own administrator access.");
    }
    const departmentId = str(fd, "departmentId");
    const jobTitle = str(fd, "jobTitle").trim();
    if (DEPT_ROLES.includes(role) && (!departmentId || !jobTitle)) return fail("Department and job title are required for department staff.");

    await db.$transaction(async (tx) => {
      await tx.user.update({ where: { id }, data: { role, isActive } });
      if (DEPT_ROLES.includes(role)) {
        await tx.employee.upsert({
          where: { userId: id },
          create: { userId: id, departmentId, jobTitle },
          update: { departmentId, jobTitle, isActive: true },
        });
      } else if (target.employee) {
        await tx.employee.update({ where: { userId: id }, data: { isActive: false } });
      }
      // Moving an employee out of a department ends their open assignments there.
      if (target.employee && (target.employee.departmentId !== departmentId || !isActive || role !== "EMPLOYEE")) {
        await tx.assignment.updateMany({
          where: { employeeId: target.employee.id, unassignedAt: null },
          data: { unassignedAt: new Date() },
        });
      }
      await audit(admin.id, "USER_UPDATED", "User", id, {
        role: { from: target.role, to: role },
        isActive: { from: target.isActive, to: isActive },
      }, tx);
    });
    revalidatePath("/admin/users");
    return ok("User updated.");
  } catch (e) {
    return handleActionError(e);
  }
}

// ---------- Settings ----------

export async function saveSettingsAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const admin = await requireUser(["SUPER_ADMIN"]);
    const changes: Record<string, string> = {};
    for (const key of Object.keys(SETTING_DEFAULTS) as SettingKey[]) {
      if (key === "overdueBasis") continue;
      const raw = str(fd, key).trim();
      const n = Number(raw);
      if (!raw || !Number.isFinite(n) || n <= 0 || n > 10000) return fail(`Invalid value for ${key}.`);
      changes[key] = String(Math.round(n));
    }
    await db.$transaction(
      Object.entries(changes).map(([key, value]) =>
        db.setting.upsert({ where: { key }, create: { key, value }, update: { value } }),
      ),
    );
    await audit(admin.id, "SETTINGS_UPDATED", "Setting", null, changes);
    revalidatePath("/admin/settings");
    return ok("Settings saved.");
  } catch (e) {
    return handleActionError(e);
  }
}
