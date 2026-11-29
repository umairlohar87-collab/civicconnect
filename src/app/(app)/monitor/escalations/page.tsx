import type { Metadata } from "next";
import Link from "next/link";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { Card, PageHeader, StatusBadge, Table, td } from "@/components/ui";
import { ActionForm, SubmitButton } from "@/components/forms";
import { runSlaCheckAction } from "@/app/actions/monitor";
import { ResolveEscalationButton } from "../../complaints/[id]/panels";
import { fmtDate, fmtDateTime } from "@/lib/format";

export const metadata: Metadata = { title: "Escalations" };

export default async function EscalationsPage({ searchParams }: { searchParams: Promise<{ show?: string }> }) {
  await requireUser(["MONITOR", "SUPER_ADMIN"]);
  const { show } = await searchParams;
  const all = show === "all";
  const rows = await db.escalation.findMany({
    where: all ? {} : { resolvedAt: null },
    include: {
      escalatedTo: { select: { fullName: true } },
      complaint: { select: { id: true, trackingCode: true, title: true, status: true, dueAt: true, department: { select: { name: true } } } },
    },
    orderBy: { escalatedAt: "desc" },
    take: 200,
  });

  return (
    <>
      <PageHeader
        title="Overdue & escalations"
        description="Complaints escalated automatically by the SLA check or flagged manually for follow-up."
        actions={
          <>
            <Link href={all ? "?" : "?show=all"} className="self-center text-sm text-blue-700 hover:underline">
              {all ? "Show open only" : "Show all (incl. handled)"}
            </Link>
            <ActionForm action={runSlaCheckAction}>
              <SubmitButton variant="secondary" size="sm">
                Run SLA check now
              </SubmitButton>
            </ActionForm>
          </>
        }
      />
      <Card bodyClassName="p-0">
        {rows.length === 0 ? (
          <p className="p-6 text-sm text-slate-500">No {all ? "" : "open "}escalations.</p>
        ) : (
          <Table head={["Complaint", "Department", "Status", "Target date", "Escalated", "Escalated to", "Reason", ""]}>
            {rows.map((e) => (
              <tr key={e.id} className="align-top hover:bg-slate-50">
                <td className={td}>
                  <Link href={`/complaints/${e.complaint.id}`} className="font-mono text-xs font-semibold text-blue-700 hover:underline">
                    {e.complaint.trackingCode}
                  </Link>
                  <p className="max-w-[16rem] truncate text-xs text-slate-600">{e.complaint.title}</p>
                </td>
                <td className={td}>{e.complaint.department.name}</td>
                <td className={td}>
                  <StatusBadge status={e.complaint.status} />
                </td>
                <td className={td}>{fmtDate(e.complaint.dueAt)}</td>
                <td className={td}>{fmtDateTime(e.escalatedAt)}</td>
                <td className={td}>{e.escalatedTo.fullName}</td>
                <td className="max-w-xs px-3 py-2.5 text-xs text-slate-600">{e.reason}</td>
                <td className={td}>
                  {e.resolvedAt ? <span className="text-xs text-emerald-700">Handled {fmtDate(e.resolvedAt)}</span> : <ResolveEscalationButton escalationId={e.id} />}
                </td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
    </>
  );
}
