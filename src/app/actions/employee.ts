"use server";

// Field employee workflow (Section 6, steps 5–6).

import { revalidatePath } from "next/cache";
import { db } from "@/lib/db";
import { requireUser, type CurrentUser } from "@/lib/auth";
import { audit } from "@/lib/audit";
import { departmentAdminIds, notify } from "@/lib/notify";
import { endActiveAssignments, transition } from "@/lib/complaint-service";
import { filesFrom, saveImageUpload } from "@/lib/storage";
import { getNumberSetting } from "@/lib/settings";
import { fail, handleActionError, ok, str, UserError, type ActionResult } from "@/lib/action";
import { reasonSchema } from "@/lib/validation";

/** Only the CURRENT assignee may act on a task. */
async function loadTask(complaintId: string, user: CurrentUser) {
  if (!user.employeeId) throw new UserError("Your account is not linked to a department.");
  const c = await db.complaint.findUnique({
    where: { id: complaintId },
    include: { category: true, assignments: { where: { unassignedAt: null } } },
  });
  if (!c || !c.assignments.some((a) => a.employeeId === user.employeeId)) {
    throw new UserError("This task is not assigned to you.");
  }
  return c;
}

async function saveEvidence(fd: FormData, complaintId: string, userId: string) {
  const file = filesFrom(fd, "evidence")[0];
  if (!file) return null;
  const saved = await saveImageUpload(file, await getNumberSetting("maxUploadMB"));
  return db.complaintAttachment.create({
    data: { ...saved, complaintId, kind: "WORK_EVIDENCE", uploadedById: userId },
  });
}

export async function acceptTaskAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const user = await requireUser(["EMPLOYEE"]);
    const c = await loadTask(str(fd, "complaintId"), user);
    await db.$transaction(async (tx) => {
      await transition(tx, { complaint: c, to: "IN_PROGRESS", actor: user, reason: "Task accepted; work started" });
      await notify([c.citizenId], {
        title: `Work started – ${c.trackingCode}`,
        message: "A field employee has started work on your complaint.",
        eventType: "STATUS_CHANGED",
        complaintId: c.id,
      }, tx);
    });
    revalidatePath(`/complaints/${c.id}`);
    return ok("Task accepted. Status is now In Progress.");
  } catch (e) {
    return handleActionError(e);
  }
}

export async function flagTaskAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const user = await requireUser(["EMPLOYEE"]);
    const c = await loadTask(str(fd, "complaintId"), user);
    const reason = reasonSchema("Reason", 10).safeParse(str(fd, "reason"));
    if (!reason.success) return fail(reason.error.issues[0].message);
    await db.$transaction(async (tx) => {
      await transition(tx, { complaint: c, to: "UNDER_REVIEW", actor: user, reason: `Task flagged by employee: ${reason.data}` });
      await endActiveAssignments(tx, c.id);
      await notify(await departmentAdminIds(c.departmentId, tx), {
        title: `Task flagged – ${c.trackingCode}`,
        message: `${user.fullName}: ${reason.data}`,
        eventType: "TASK_FLAGGED",
        complaintId: c.id,
      }, tx);
    });
    revalidatePath("/employee");
    return ok("Task flagged and returned to the department administrator.");
  } catch (e) {
    return handleActionError(e);
  }
}

export async function addWorkUpdateAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const user = await requireUser(["EMPLOYEE"]);
    const c = await loadTask(str(fd, "complaintId"), user);
    if (c.status !== "IN_PROGRESS") return fail("Accept the task before posting progress updates.");
    const note = reasonSchema("Progress note", 5).safeParse(str(fd, "note"));
    if (!note.success) return fail(note.error.issues[0].message);

    const attachment = await saveEvidence(fd, c.id, user.id);
    await db.$transaction(async (tx) => {
      await tx.workUpdate.create({
        data: { complaintId: c.id, employeeId: user.employeeId!, progressNote: note.data, attachmentId: attachment?.id ?? null },
      });
      await notify([c.citizenId], {
        title: `Progress update – ${c.trackingCode}`,
        message: note.data.slice(0, 200),
        eventType: "WORK_UPDATE",
        complaintId: c.id,
      }, tx);
      await audit(user.id, "WORK_UPDATE", "Complaint", c.id, { evidence: !!attachment }, tx);
    });
    revalidatePath(`/complaints/${c.id}`);
    return ok("Progress update saved.");
  } catch (e) {
    return handleActionError(e);
  }
}

export async function submitResolutionAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const user = await requireUser(["EMPLOYEE"]);
    const c = await loadTask(str(fd, "complaintId"), user);
    // Business rule: resolution requires a work note; evidence may be required by category.
    const note = reasonSchema("Resolution note", 10).safeParse(str(fd, "note"));
    if (!note.success) return fail(note.error.issues[0].message);

    const hasNewEvidence = filesFrom(fd, "evidence").length > 0;
    if (c.category.requiresEvidence && !hasNewEvidence) {
      const prior = await db.complaintAttachment.count({ where: { complaintId: c.id, kind: "WORK_EVIDENCE" } });
      if (prior === 0) return fail(`Photo evidence is required for "${c.category.name}" complaints.`);
    }
    if (c.status !== "IN_PROGRESS") return fail("Only in-progress tasks can be submitted for verification.");

    const attachment = await saveEvidence(fd, c.id, user.id);
    await db.$transaction(async (tx) => {
      await tx.workUpdate.create({
        data: {
          complaintId: c.id,
          employeeId: user.employeeId!,
          progressNote: note.data,
          isResolution: true,
          attachmentId: attachment?.id ?? null,
        },
      });
      await transition(tx, {
        complaint: c,
        to: "RESOLVED",
        actor: user,
        reason: `Work completed: ${note.data}`,
        data: { resolvedAt: new Date() },
      });
      await notify(await departmentAdminIds(c.departmentId, tx), {
        title: `Awaiting verification – ${c.trackingCode}`,
        message: `${user.fullName} submitted the work for verification.`,
        eventType: "RESOLVED",
        complaintId: c.id,
      }, tx);
      await notify([c.citizenId], {
        title: `Work completed – ${c.trackingCode}`,
        message: "The work has been completed and is awaiting verification by the department.",
        eventType: "RESOLVED",
        complaintId: c.id,
      }, tx);
    });
    revalidatePath(`/complaints/${c.id}`);
    return ok("Submitted for verification.");
  } catch (e) {
    return handleActionError(e);
  }
}
