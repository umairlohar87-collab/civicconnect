import type { Prisma, PrismaClient } from "@prisma/client";
import { db } from "./db";
import type { EventType } from "./constants";

type Tx = Prisma.TransactionClient | PrismaClient;

export async function notify(
  userIds: (string | null | undefined)[],
  n: { title: string; message: string; eventType: EventType; complaintId?: string },
  tx: Tx = db,
) {
  const unique = [...new Set(userIds.filter((x): x is string => !!x))];
  if (unique.length === 0) return;
  await tx.notification.createMany({
    data: unique.map((userId) => ({
      userId,
      title: n.title,
      message: n.message,
      eventType: n.eventType,
      complaintId: n.complaintId ?? null,
    })),
  });
}

export async function departmentAdminIds(departmentId: string, tx: Tx = db): Promise<string[]> {
  const rows = await tx.employee.findMany({
    where: { departmentId, isActive: true, user: { role: "DEPT_ADMIN", isActive: true } },
    select: { userId: true },
  });
  return rows.map((r) => r.userId);
}

export async function monitorIds(tx: Tx = db): Promise<string[]> {
  const rows = await tx.user.findMany({ where: { role: "MONITOR", isActive: true }, select: { id: true } });
  return rows.map((r) => r.id);
}

export async function currentAssigneeUserId(complaintId: string, tx: Tx = db): Promise<string | null> {
  const a = await tx.assignment.findFirst({
    where: { complaintId, unassignedAt: null },
    include: { employee: true },
    orderBy: { assignedAt: "desc" },
  });
  return a?.employee.userId ?? null;
}
