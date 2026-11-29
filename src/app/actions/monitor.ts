"use server";

import { revalidatePath } from "next/cache";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { audit } from "@/lib/audit";
import { departmentAdminIds, notify } from "@/lib/notify";
import { runSlaCheck } from "@/lib/sla";
import { fail, handleActionError, ok, str, type ActionResult } from "@/lib/action";
import { reasonSchema } from "@/lib/validation";

export async function runSlaCheckAction(): Promise<ActionResult> {
  try {
    const user = await requireUser(["MONITOR", "SUPER_ADMIN", "DEPT_ADMIN"]);
    const n = await runSlaCheck(user.id);
    revalidatePath("/", "layout");
    return ok(n === 0 ? "SLA check complete. No new overdue complaints." : `SLA check complete. ${n} complaint(s) escalated.`);
  } catch (e) {
    return handleActionError(e);
  }
}

/** Monitoring officer flags a case for follow-up (manual escalation). */
export async function flagFollowUpAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const user = await requireUser(["MONITOR", "SUPER_ADMIN"]);
    const c = await db.complaint.findUnique({ where: { id: str(fd, "complaintId") } });
    if (!c) return fail("Complaint not found.");
    const reason = reasonSchema("Reason", 5).safeParse(str(fd, "reason"));
    if (!reason.success) return fail(reason.error.issues[0].message);
    const admins = await departmentAdminIds(c.departmentId);
    if (admins.length === 0) return fail("This department has no active administrator to escalate to.");
    await db.$transaction(async (tx) => {
      const esc = await tx.escalation.create({
        data: { complaintId: c.id, escalatedToId: admins[0], reason: `Follow-up requested by ${user.fullName}: ${reason.data}` },
      });
      await notify(admins, {
        title: `Follow-up requested – ${c.trackingCode}`,
        message: reason.data,
        eventType: "ESCALATED",
        complaintId: c.id,
      }, tx);
      await audit(user.id, "FLAGGED_FOR_FOLLOW_UP", "Escalation", esc.id, { complaintId: c.id }, tx);
    });
    revalidatePath(`/complaints/${c.id}`);
    return ok("Case flagged for follow-up. The department administrator was notified.");
  } catch (e) {
    return handleActionError(e);
  }
}

export async function resolveEscalationAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const user = await requireUser(["MONITOR", "SUPER_ADMIN", "DEPT_ADMIN"]);
    const esc = await db.escalation.findUnique({ where: { id: str(fd, "escalationId") }, include: { complaint: true } });
    if (!esc || esc.resolvedAt) return fail("Escalation not found or already resolved.");
    if (user.role === "DEPT_ADMIN" && esc.complaint.departmentId !== user.departmentId) return fail("Not permitted.");
    await db.$transaction(async (tx) => {
      await tx.escalation.update({ where: { id: esc.id }, data: { resolvedAt: new Date() } });
      await audit(user.id, "ESCALATION_RESOLVED", "Escalation", esc.id, undefined, tx);
    });
    revalidatePath("/", "layout");
    return ok("Escalation marked as handled.");
  } catch (e) {
    return handleActionError(e);
  }
}
