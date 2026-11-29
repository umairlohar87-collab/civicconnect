// SLA, overdue and escalation rules.
// Overdue is a FLAG computed from dueAt (not a replacement status), using
// calendar days consistently, as recommended in Section 6 of the plan.

import { db } from "./db";
import { audit } from "./audit";
import { departmentAdminIds, monitorIds, notify, currentAssigneeUserId } from "./notify";
import { FINAL_STATUSES, PRIORITY_SLA_FACTOR, type Priority, type Status } from "./constants";

const DAY = 24 * 60 * 60 * 1000;

export function computeDueDate(slaDays: number, priority: Priority, from: Date = new Date()): Date {
  const days = Math.max(1, Math.round(slaDays * PRIORITY_SLA_FACTOR[priority]));
  return new Date(from.getTime() + days * DAY);
}

export function isOverdue(c: { status: string; dueAt: Date | null }, now = new Date()): boolean {
  if (!c.dueAt) return false;
  if (FINAL_STATUSES.includes(c.status as Status)) return false;
  return c.dueAt.getTime() < now.getTime();
}

/** True if `date` is no more than `days` calendar days in the past. */
export function isWithinDays(date: Date | null, days: number, now = new Date()): boolean {
  return !!date && now.getTime() - date.getTime() <= days * 86400000;
}

/** Prisma filter equivalent of `isOverdue`. */
export function overdueWhere(now = new Date()) {
  return { dueAt: { lt: now }, status: { notIn: FINAL_STATUSES as string[] } };
}

/**
 * Finds overdue complaints with no open escalation, escalates them to the
 * department administrator (supervisor) and notifies monitoring officers.
 * Idempotent: safe to run on every dashboard load or from a scheduled job.
 */
export async function runSlaCheck(actorUserId: string | null = null): Promise<number> {
  const now = new Date();
  const overdue = await db.complaint.findMany({
    where: { ...overdueWhere(now), escalations: { none: { resolvedAt: null } } },
    select: { id: true, trackingCode: true, departmentId: true, dueAt: true },
    take: 200,
  });
  if (overdue.length === 0) return 0;

  const monitors = await monitorIds();
  let created = 0;
  for (const c of overdue) {
    const admins = await departmentAdminIds(c.departmentId);
    const escalateTo = admins[0] ?? monitors[0];
    if (!escalateTo) continue;
    await db.$transaction(async (tx) => {
      await tx.escalation.create({
        data: {
          complaintId: c.id,
          escalatedToId: escalateTo,
          reason: `Target date ${c.dueAt?.toISOString().slice(0, 10)} exceeded (automatic SLA check).`,
        },
      });
      const assignee = await currentAssigneeUserId(c.id, tx);
      await notify(
        [...admins, ...monitors, assignee],
        {
          title: `Overdue: ${c.trackingCode}`,
          message: `Complaint ${c.trackingCode} has passed its target date and was escalated.`,
          eventType: "OVERDUE",
          complaintId: c.id,
        },
        tx,
      );
      await audit(actorUserId, "SLA_ESCALATION", "Complaint", c.id, { automatic: actorUserId === null }, tx);
    });
    created++;
  }
  return created;
}

/** Close any open escalations once the complaint reaches a final state. */
export async function resolveEscalations(complaintId: string, tx: Pick<typeof db, "escalation"> = db) {
  await tx.escalation.updateMany({ where: { complaintId, resolvedAt: null }, data: { resolvedAt: new Date() } });
}
