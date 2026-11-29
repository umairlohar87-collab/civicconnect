import type { Prisma, PrismaClient } from "@prisma/client";
import { db } from "./db";

type Tx = Prisma.TransactionClient | PrismaClient;

/**
 * Records a security- or workflow-relevant action.
 * Never pass passwords, tokens or unnecessary personal data in `details`.
 */
export async function audit(
  actorUserId: string | null,
  action: string,
  entityType: string,
  entityId: string | null,
  details?: Record<string, unknown> | string,
  tx: Tx = db,
) {
  await tx.auditLog.create({
    data: {
      actorUserId,
      action,
      entityType,
      entityId,
      details: details === undefined ? null : typeof details === "string" ? details : JSON.stringify(details),
    },
  });
}
