import type { Metadata } from "next";
import Link from "next/link";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { overdueWhere, runSlaCheck } from "@/lib/sla";
import { computeReport, parseFilters } from "@/lib/reports";
import { Card, PageHeader, StatCard } from "@/components/ui";
import { ComplaintTable } from "@/components/complaints";
import { ActionForm, SubmitButton } from "@/components/forms";
import { runSlaCheckAction } from "@/app/actions/monitor";
import { HBarChart, TrendChart } from "@/components/charts";
import { fmtDays, fmtRelative } from "@/lib/format";

export const metadata: Metadata = { title: "Monitoring overview" };

export default async function MonitorOverview() {
  const user = await requireUser(["MONITOR"]);
  await runSlaCheck();
  const [r, overdue, escalations, lowRatings] = await Promise.all([
    computeReport(user, parseFilters({})),
    db.complaint.findMany({
      where: overdueWhere(),
      include: { category: { select: { name: true } }, department: { select: { name: true } } },
      orderBy: { dueAt: "asc" },
      take: 10,
    }),
    db.escalation.count({ where: { resolvedAt: null } }),
    db.feedback.findMany({
      where: { rating: { lte: 2 } },
      include: { complaint: { select: { id: true, trackingCode: true, title: true, department: { select: { name: true } } } } },
      orderBy: { createdAt: "desc" },
      take: 6,
    }),
  ]);

  return (
    <>
      <PageHeader
        title="Monitoring overview"
        description="Overdue cases, escalations, citizen feedback and department performance (last 6 months unless stated)."
        actions={
          <ActionForm action={runSlaCheckAction}>
            <SubmitButton variant="secondary" size="sm">
              Run SLA check now
            </SubmitButton>
          </ActionForm>
        }
      />
      <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-5">
        <StatCard label="Overdue now" value={r.overdue} tone="danger" href="/complaints?view=overdue" />
        <StatCard label="Open escalations" value={escalations} tone="warning" href="/monitor/escalations" />
        <StatCard label="Open complaints" value={r.open} />
        <StatCard label="Avg. time to close" value={r.avgResolutionMs ? fmtDays(r.avgResolutionMs) : "—"} hint="Submission → verified closure" />
        <StatCard label="Satisfaction" value={r.avgRating ? `${r.avgRating.toFixed(1)}/5` : "—"} hint={`${r.ratingCount} ratings`} href="/monitor/feedback" />
      </div>
      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="Most overdue" bodyClassName="p-0" className="xl:col-span-2" actions={<Link href="/monitor/escalations" className="text-sm text-blue-700 hover:underline">Escalation queue</Link>}>
          <ComplaintTable rows={overdue} showDepartment empty="No overdue complaints." />
        </Card>
        <Card title="Received vs closed">
          <TrendChart data={r.trend} />
        </Card>
        <Card title="Volume by department" description="Different complaint types have different workloads.">
          <HBarChart data={r.byDepartment} color="#7c3aed" />
        </Card>
        <Card title="Recent low ratings (1–2★)" className="xl:col-span-2">
          {lowRatings.length === 0 ? (
            <p className="text-sm text-slate-500">No low ratings.</p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {lowRatings.map((f) => (
                <li key={f.id} className="flex flex-wrap items-start justify-between gap-2 py-2.5 text-sm">
                  <div>
                    <Link href={`/complaints/${f.complaint.id}`} className="font-medium text-blue-700 hover:underline">
                      {f.complaint.trackingCode} — {f.complaint.title}
                    </Link>
                    <p className="text-slate-600">{f.comment ?? <em className="text-slate-400">No comment</em>}</p>
                  </div>
                  <div className="text-right text-xs text-slate-500">
                    <p className="text-amber-600">{"★".repeat(f.rating)}{"☆".repeat(5 - f.rating)}</p>
                    <p>
                      {f.complaint.department.name} · {fmtRelative(f.createdAt)}
                    </p>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}
