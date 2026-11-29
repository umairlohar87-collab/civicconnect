import type { Metadata } from "next";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { Card, PageHeader } from "@/components/ui";
import { ComplaintTable } from "@/components/complaints";

export const metadata: Metadata = { title: "Completed work" };

export default async function CompletedWorkPage() {
  const user = await requireUser(["EMPLOYEE"]);
  const rows = await db.complaint.findMany({
    where: {
      status: "CLOSED",
      // Work the employee actually resolved (not tasks later reassigned away).
      workUpdates: { some: { employeeId: user.employeeId ?? "__none__", isResolution: true } },
    },
    include: { category: { select: { name: true } } },
    orderBy: { closedAt: "desc" },
    take: 100,
  });
  return (
    <>
      <PageHeader title="Completed work" description="Complaints you resolved that were verified and closed." />
      <Card bodyClassName="p-0">
        <ComplaintTable rows={rows} empty="No verified completed work yet." />
      </Card>
    </>
  );
}
