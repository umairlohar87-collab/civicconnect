// Core workflow operation shared by all role-specific actions.
// Applies a validated status transition, records history and audit.

import type { Prisma } from "@prisma/client";
import { canTransition } from "./workflow";
import { audit } from "./audit";
import { STATUS_SHORT, type Role, type Status } from "./constants";
import { UserError } from "./action";

type Tx = Prisma.TransactionClient;

export async function transition(
  tx: Tx,
  args: {
    complaint: { id: string; status: string };
    to: Status;
    actor: { id: string; role: Role };
    reason?: string | null;
    data?: Prisma.ComplaintUpdateInput;
  },
) {
  const { complaint, to, actor } = args;
  if (!canTransition(complaint.status, to, actor.role)) {
    throw new UserError(
      `Cannot move a complaint from "${STATUS_SHORT[complaint.status as Status] ?? complaint.status}" to "${STATUS_SHORT[to]}".`,
    );
  }
  // Optimistic concurrency: the update only succeeds if the status has not
  // changed since we read it (otherwise Prisma throws P2025).
  await tx.complaint.update({
    where: { id: complaint.id, status: complaint.status },
    data: { status: to, ...args.data },
  });
  await tx.statusHistory.create({
    data: {
      complaintId: complaint.id,
      oldStatus: complaint.status,
      newStatus: to,
      changedById: actor.id,
      reason: args.reason ?? null,
    },
  });
  await audit(actor.id, "STATUS_CHANGE", "Complaint", complaint.id, { from: complaint.status, to }, tx);
}

export async function endActiveAssignments(tx: Tx, complaintId: string) {
  await tx.assignment.updateMany({ where: { complaintId, unassignedAt: null }, data: { unassignedAt: new Date() } });
}
