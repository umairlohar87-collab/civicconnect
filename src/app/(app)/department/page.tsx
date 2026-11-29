import type { Metadata } from "next";
import Link from "next/link";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { runSlaCheck, overdueWhere } from "@/lib/sla";
import { computeReport, parseFilters } from "@/lib/reports";
import { Card, PageHeader, StatCard, buttonClass } from "@/components/ui";
import { ComplaintTable } from "@/components/complaints";
import { HBarChart, TrendChart, WorkloadChart } from "@/components/charts";
import { fmtDays } from "@/lib/format";

export const metadata: Metadata = { title: "Department dashboard" };

const listInclude = {
  category: { select: { name: true } },
  assignments: { where: { unassignedAt: null }, include: { employee: { include: { user: { select: { fullName: true } } } } } },
} as const;

export default async function DepartmentDashboard() {
  const user = await requireUser(["DEPT_ADMIN"]);
  if (!user.departmentId) {
    return <PageHeader title="Department dashboard" description="Your account is not linked to a department. Contact the super administrator." />;
  }
  await runSlaCheck(); // idempotent overdue → escalation sweep
  const dept = { departmentId: user.departmentId };
  const filters = parseFilters({});

  const [queue, verify, overdue, counts, report, escalations] = await Promise.all([
    db.complaint.findMany({
      where: { ...dept, status: { in: ["SUBMITTED", "UNDER_REVIEW", "REOPENED"] } },
      include: listInclude,
      orderBy: { createdAt: "asc" },
      take: 8,
    }),
    db.complaint.findMany({ where: { ...dept, status: "RESOLVED" }, include: listInclude, orderBy: { resolvedAt: "asc" }, take: 8 }),
    db.complaint.findMany({ where: { ...dept, ...overdueWhere() }, include: listInclude, orderBy: { dueAt: "asc" }, take: 8 }),
    db.complaint.groupBy({ by: ["status"], where: dept, _count: true }),
    computeReport(user, filters),
    db.escalation.count({ where: { resolvedAt: null, complaint: dept } }),
  ]);
  const count = (s: string[]) => counts.filter((c) => s.includes(c.status)).reduce((a, c) => a + c._count, 0);
  const rows = (list: typeof queue) => list.map((r) => ({ ...r, assignee: r.assignments[0]?.employee.user.fullName ?? null }));

  return (
    <>
      <PageHeader
        title={user.departmentName ?? "Department"}
        description="Review incoming complaints, assign field staff, verify completed work and monitor deadlines."
        actions={
          <Link href="/reports" className={buttonClass("secondary")}>
            Department reports
          </Link>
        }
      />
      <div className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        <StatCard label="To review" value={count(["SUBMITTED", "UNDER_REVIEW", "REOPENED"])} href="/complaints?view=queue" />
        <StatCard label="Waiting on citizen" value={count(["NEEDS_INFO"])} href="/complaints?status=NEEDS_INFO" />
        <StatCard label="In the field" value={count(["ASSIGNED", "IN_PROGRESS"])} href="/complaints?status=IN_PROGRESS" />
        <StatCard label="Awaiting verification" value={count(["RESOLVED"])} tone="warning" href="/complaints?status=RESOLVED" />
        <StatCard label="Overdue" value={report.overdue} tone="danger" href="/complaints?view=overdue" hint={`${escalations} open escalation${escalations === 1 ? "" : "s"}`} />
        <StatCard
          label="Avg. time to close"
          value={report.avgResolutionMs ? fmtDays(report.avgResolutionMs) : "—"}
          tone="success"
          hint="Submission → verified closure, last 6 months"
        />
      </div>

      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="Review queue (oldest first)" actions={<Link href="/complaints?view=queue" className="text-sm text-blue-700 hover:underline">Open queue</Link>} bodyClassName="p-0" className="xl:col-span-2">
          <ComplaintTable rows={rows(queue)} empty="The review queue is empty." />
        </Card>
        <Card title="Awaiting verification" actions={<Link href="/complaints?status=RESOLVED" className="text-sm text-blue-700 hover:underline">View all</Link>} bodyClassName="p-0" className="xl:col-span-2">
          <ComplaintTable rows={rows(verify)} showAssignee empty="Nothing awaiting verification." />
        </Card>
        <Card title="Overdue" description="Past target date and not closed." bodyClassName="p-0" className="xl:col-span-2">
          <ComplaintTable rows={rows(overdue)} showAssignee empty="No overdue complaints. 🎉" />
        </Card>
        <Card title="Received vs closed" description="Last 6 months, by month">
          <TrendChart data={report.trend} />
        </Card>
        <Card title="Employee workload" description="Active tasks now · closed in the last 6 months">
          <WorkloadChart data={report.workload} />
        </Card>
        <Card title="Complaints by category" description="Last 6 months">
          <HBarChart data={report.byCategory} />
        </Card>
        <Card title="Complaints by area" description="Last 6 months">
          <HBarChart data={report.byArea} color="#0d9488" />
        </Card>
      </div>
    </>
  );
}
