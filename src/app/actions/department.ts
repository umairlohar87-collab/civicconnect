"use server";

// Department administrator workflow: review, request info, reject,
// prioritise, assign/reassign, verify and close (Section 6, steps 3–7).

import { revalidatePath } from "next/cache";
import { db } from "@/lib/db";
import { requireUser, type CurrentUser } from "@/lib/auth";
import { audit } from "@/lib/audit";
import { notify, currentAssigneeUserId } from "@/lib/notify";
import { canManageDepartment } from "@/lib/rbac";
import { endActiveAssignments, transition } from "@/lib/complaint-service";
import { resolveEscalations } from "@/lib/sla";
import { fail, handleActionError, ok, str, UserError, type ActionResult } from "@/lib/action";
import { assignSchema, reasonSchema } from "@/lib/validation";
import { PRIORITIES, PRIORITY_LABELS, type Priority } from "@/lib/constants";

async function loadManaged(complaintId: string, user: CurrentUser) {
  const c = await db.complaint.findUnique({ where: { id: complaintId } });
  if (!c || !canManageDepartment(user, c.departmentId)) throw new UserError("Complaint not found or not in your department.");
  return c;
}

const ADMIN_ROLES = ["DEPT_ADMIN", "SUPER_ADMIN"] as const;

function done(id: string, message: string): ActionResult {
  revalidatePath(`/complaints/${id}`);
  return ok(message);
}

export async function startReviewAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const user = await requireUser([...ADMIN_ROLES]);
    const c = await loadManaged(str(fd, "complaintId"), user);
    await db.$transaction(async (tx) => {
      await transition(tx, { complaint: c, to: "UNDER_REVIEW", actor: user, reason: "Review started" });
      await notify([c.citizenId], {
        title: `Under review – ${c.trackingCode}`,
        message: "Your complaint is now being reviewed by the responsible department.",
        eventType: "STATUS_CHANGED",
        complaintId: c.id,
      }, tx);
    });
    return done(c.id, "Complaint moved to Under Review.");
  } catch (e) {
    return handleActionError(e);
  }
}

export async function requestInfoAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const user = await requireUser([...ADMIN_ROLES]);
    const c = await loadManaged(str(fd, "complaintId"), user);
    const reason = reasonSchema("Information request", 5).safeParse(str(fd, "reason"));
    if (!reason.success) return fail(reason.error.issues[0].message);
    await db.$transaction(async (tx) => {
      await transition(tx, { complaint: c, to: "NEEDS_INFO", actor: user, reason: reason.data, data: { infoRequest: reason.data } });
      await notify([c.citizenId], {
        title: `More information needed – ${c.trackingCode}`,
        message: reason.data,
        eventType: "INFO_REQUESTED",
        complaintId: c.id,
      }, tx);
    });
    return done(c.id, "Information requested from the citizen.");
  } catch (e) {
    return handleActionError(e);
  }
}

export async function rejectAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const user = await requireUser([...ADMIN_ROLES]);
    const c = await loadManaged(str(fd, "complaintId"), user);
    // Business rule: rejection requires a reason visible to the citizen.
    const reason = reasonSchema("Rejection reason", 10).safeParse(str(fd, "reason"));
    if (!reason.success) return fail(reason.error.issues[0].message);
    await db.$transaction(async (tx) => {
      await transition(tx, { complaint: c, to: "REJECTED", actor: user, reason: reason.data, data: { rejectionReason: reason.data } });
      await endActiveAssignments(tx, c.id);
      await resolveEscalations(c.id, tx);
      await notify([c.citizenId], {
        title: `Complaint rejected – ${c.trackingCode}`,
        message: `Reason: ${reason.data}`,
        eventType: "REJECTED",
        complaintId: c.id,
      }, tx);
    });
    return done(c.id, "Complaint rejected. The citizen can see the reason.");
  } catch (e) {
    return handleActionError(e);
  }
}

export async function assignAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const user = await requireUser([...ADMIN_ROLES]);
    const parsed = assignSchema.safeParse(Object.fromEntries(fd));
    if (!parsed.success) return fail(parsed.error.issues[0].message);
    const { complaintId, employeeId, priority, dueAt, notes } = parsed.data;
    const c = await loadManaged(complaintId, user);

    const employee = await db.employee.findUnique({ where: { id: employeeId }, include: { user: true } });
    if (!employee || !employee.isActive || !employee.user.isActive || employee.user.role !== "EMPLOYEE" || employee.departmentId !== c.departmentId) {
      return fail("Choose an active field employee from this complaint's department.");
    }
    if (dueAt.getTime() < Date.now() - 86400000) return fail("Target date cannot be in the past.");

    const current = await db.assignment.findFirst({ where: { complaintId: c.id, unassignedAt: null } });
    if (current?.employeeId === employeeId && c.status === "ASSIGNED" && c.priority === priority && c.dueAt?.getTime() === dueAt.getTime()) {
      return fail("Nothing changed.");
    }
    const isReassign = !!current;
    const previousUserId = isReassign ? await currentAssigneeUserId(c.id) : null;

    await db.$transaction(async (tx) => {
      await endActiveAssignments(tx, c.id);
      await tx.assignment.create({
        data: { complaintId: c.id, employeeId, assignedById: user.id, notes: notes ?? null },
      });
      await transition(tx, {
        complaint: c,
        to: "ASSIGNED",
        actor: user,
        reason: `${isReassign ? "Reassigned" : "Assigned"} to ${employee.user.fullName} · priority ${PRIORITY_LABELS[priority]}${notes ? ` · ${notes}` : ""}`,
        data: { priority, dueAt },
      });
      await notify([employee.userId], {
        title: `New task – ${c.trackingCode}`,
        message: `You were assigned "${c.title}" (${PRIORITY_LABELS[priority]} priority, due ${dueAt.toISOString().slice(0, 10)}).`,
        eventType: "ASSIGNED",
        complaintId: c.id,
      }, tx);
      if (previousUserId && previousUserId !== employee.userId) {
        await notify([previousUserId], {
          title: `Task reassigned – ${c.trackingCode}`,
          message: "This complaint has been reassigned to another employee.",
          eventType: "ASSIGNED",
          complaintId: c.id,
        }, tx);
      }
      await notify([c.citizenId], {
        title: `Assigned – ${c.trackingCode}`,
        message: "A field employee has been assigned to your complaint.",
        eventType: "STATUS_CHANGED",
        complaintId: c.id,
      }, tx);
      await audit(user.id, isReassign ? "COMPLAINT_REASSIGNED" : "COMPLAINT_ASSIGNED", "Complaint", c.id, { employeeId, priority }, tx);
    });
    return done(c.id, isReassign ? "Complaint reassigned." : "Complaint assigned.");
  } catch (e) {
    return handleActionError(e);
  }
}

export async function setPriorityAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const user = await requireUser([...ADMIN_ROLES]);
    const c = await loadManaged(str(fd, "complaintId"), user);
    const priority = str(fd, "priority") as Priority;
    if (!PRIORITIES.includes(priority)) return fail("Invalid priority.");
    if (c.status === "CLOSED" || c.status === "REJECTED") return fail("Closed records are read-only.");
    const dueRaw = str(fd, "dueAt");
    const dueAt = dueRaw ? new Date(`${dueRaw}T23:59:59`) : c.dueAt;
    await db.$transaction(async (tx) => {
      await tx.complaint.update({ where: { id: c.id }, data: { priority, dueAt } });
      await audit(user.id, "PRIORITY_CHANGED", "Complaint", c.id, { from: c.priority, to: priority, dueAt: dueAt?.toISOString() }, tx);
    });
    return done(c.id, "Priority and target date updated.");
  } catch (e) {
    return handleActionError(e);
  }
}

export async function verifyCloseAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const user = await requireUser([...ADMIN_ROLES]);
    const c = await loadManaged(str(fd, "complaintId"), user);
    const note = str(fd, "note").trim();
    const assignee = await currentAssigneeUserId(c.id);
    await db.$transaction(async (tx) => {
      await transition(tx, {
        complaint: c,
        to: "CLOSED",
        actor: user,
        reason: note ? `Resolution verified: ${note}` : "Resolution verified",
        data: { closedAt: new Date() },
      });
      await endActiveAssignments(tx, c.id);
      await resolveEscalations(c.id, tx);
      await notify([c.citizenId], {
        title: `Resolved & closed – ${c.trackingCode}`,
        message: "Your complaint has been resolved and verified. Please rate the outcome or request reopening if the issue persists.",
        eventType: "CLOSED",
        complaintId: c.id,
      }, tx);
      await notify([assignee], {
        title: `Work verified – ${c.trackingCode}`,
        message: "Your resolution was verified and the complaint is closed.",
        eventType: "VERIFIED",
        complaintId: c.id,
      }, tx);
    });
    return done(c.id, "Resolution verified and complaint closed.");
  } catch (e) {
    return handleActionError(e);
  }
}

export async function returnForWorkAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const user = await requireUser([...ADMIN_ROLES]);
    const c = await loadManaged(str(fd, "complaintId"), user);
    const reason = reasonSchema("Explanation", 5).safeParse(str(fd, "reason"));
    if (!reason.success) return fail(reason.error.issues[0].message);
    const assignee = await currentAssigneeUserId(c.id);
    if (!assignee) return fail("No active assignee. Reassign the complaint instead.");
    await db.$transaction(async (tx) => {
      await transition(tx, { complaint: c, to: "IN_PROGRESS", actor: user, reason: `Returned for more work: ${reason.data}`, data: { resolvedAt: null } });
      await notify([assignee], {
        title: `Returned for more work – ${c.trackingCode}`,
        message: reason.data,
        eventType: "RETURNED",
        complaintId: c.id,
      }, tx);
    });
    return done(c.id, "Returned to the employee for further work.");
  } catch (e) {
    return handleActionError(e);
  }
}
