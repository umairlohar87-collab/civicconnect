import type { Metadata } from "next";
import Link from "next/link";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { computeReport, filterQuery, parseFilters } from "@/lib/reports";
import { fmtDate, fmtDays, isoDay } from "@/lib/format";
import { Card, PageHeader, StatCard, buttonClass, inputClass } from "@/components/ui";
import { HBarChart, SimplePie, StatusDonut, TrendChart, WorkloadChart } from "@/components/charts";
import { ComplaintsMap } from "@/components/map";
import { AREA_NAMES, PRIORITY_LABELS, type Priority } from "@/lib/constants";

export const metadata: Metadata = { title: "Reports & analytics" };

export default async function ReportsPage({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const user = await requireUser(["SUPER_ADMIN", "DEPT_ADMIN", "MONITOR"]);
  const sp = await searchParams;
  const f = parseFilters(sp);
  const isDept = user.role === "DEPT_ADMIN";

  const [r, departments, categories] = await Promise.all([
    computeReport(user, f),
    isDept ? Promise.resolve([]) : db.department.findMany({ select: { id: true, name: true }, orderBy: { name: "asc" } }),
    db.category.findMany({
      where: isDept ? { departmentId: user.departmentId ?? "" } : {},
      select: { id: true, name: true },
      orderBy: { name: "asc" },
    }),
  ]);
  const days = Math.round((f.to.getTime() - f.from.getTime()) / 86400000);
  const pct = (x: number | null) => (x == null ? "—" : `${Math.round(x * 100)}%`);

  return (
    <>
      <PageHeader
        title="Reports & analytics"
        description={
          <>
            {isDept ? `${user.departmentName} · ` : ""}Complaints submitted between <strong>{fmtDate(f.from)}</strong> and <strong>{fmtDate(f.to)}</strong> ({days} days).
          </>
        }
        actions={
          <a href={`/api/reports/export?${filterQuery(f)}`} className={buttonClass("secondary")}>
            Export CSV
          </a>
        }
      />

      <form method="get" className="mb-6 flex flex-wrap items-end gap-3 rounded-lg border border-slate-200 bg-white p-3 shadow-sm">
        <label className="block">
          <span className="text-xs font-medium text-slate-600">From</span>
          <input type="date" name="from" defaultValue={isoDay(f.from)} className={`${inputClass} mt-1 py-1.5`} />
        </label>
        <label className="block">
          <span className="text-xs font-medium text-slate-600">To</span>
          <input type="date" name="to" defaultValue={isoDay(f.to)} className={`${inputClass} mt-1 py-1.5`} />
        </label>
        {!isDept && (
          <label className="block min-w-[10rem] flex-1">
            <span className="text-xs font-medium text-slate-600">Department</span>
            <select name="departmentId" defaultValue={f.departmentId ?? ""} className={`${inputClass} mt-1 py-1.5`}>
              <option value="">All departments</option>
              {departments.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
          </label>
        )}
        <label className="block min-w-[10rem] flex-1">
          <span className="text-xs font-medium text-slate-600">Category</span>
          <select name="categoryId" defaultValue={f.categoryId ?? ""} className={`${inputClass} mt-1 py-1.5`}>
            <option value="">All categories</option>
            {categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
        <label className="block min-w-[10rem] flex-1">
          <span className="text-xs font-medium text-slate-600">Area</span>
          <select name="area" defaultValue={f.area ?? ""} className={`${inputClass} mt-1 py-1.5`}>
            <option value="">All areas</option>
            {AREA_NAMES.map((a) => (
              <option key={a} value={a}>
                {a}
              </option>
            ))}
          </select>
        </label>
        <button className={buttonClass("primary", "sm")}>Apply</button>
        <Link href="/reports" className={buttonClass("secondary", "sm")}>
          Reset
        </Link>
      </form>

      <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard label="Received in period" value={r.total} hint={`${r.thisMonth} received this calendar month`} />
        <StatCard label="Open now (of these)" value={r.open} tone="warning" hint="Not closed or rejected" />
        <StatCard
          label="Resolution rate"
          value={pct(r.resolutionRate)}
          tone="success"
          hint={`${r.resolved} resolved or closed ÷ ${r.resolutionDenominator} received (excl. ${r.rejected} rejected)`}
        />
        <StatCard
          label="Avg. time to close"
          value={r.avgResolutionMs ? fmtDays(r.avgResolutionMs) : "—"}
          hint={`Submission → verified closure, mean of ${r.closedCount} closed complaints`}
        />
        <StatCard label="Overdue now" value={r.overdue} tone="danger" hint="Past target date, not closed/rejected (any submission date)" href="/complaints?view=overdue" />
        <StatCard
          label="Oldest open complaint"
          value={r.oldestOpenAgeDays != null ? `${r.oldestOpenAgeDays} d` : "—"}
          hint={r.oldestOpen ? <Link href={`/complaints/${r.oldestOpen.id}`} className="font-mono text-blue-700 hover:underline">{r.oldestOpen.trackingCode}</Link> : "No open complaints"}
        />
        <StatCard label="Citizen satisfaction" value={r.avgRating ? `${r.avgRating.toFixed(1)} / 5` : "—"} hint={`Average of ${r.ratingCount} ratings`} />
        <StatCard
          label="Urgent + high priority"
          value={r.byPriority.filter((p) => p.name === "URGENT" || p.name === "HIGH").reduce((a, b) => a + b.value, 0)}
          hint="Received in period"
        />
      </div>

      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="Received vs closed per month" description="Received counted by submission month; closed counted by closure month.">
          <TrendChart data={r.trend} />
        </Card>
        <Card title="Current status of complaints received in period">
          <StatusDonut data={r.byStatus} />
        </Card>
        <Card title="Complaints by category">
          <HBarChart data={r.byCategory} />
        </Card>
        {!isDept && (
          <Card title="Complaints by department" description="Volumes differ by complaint type — compare with care.">
            <HBarChart data={r.byDepartment} color="#7c3aed" />
          </Card>
        )}
        <Card title="Complaints by area">
          <HBarChart data={r.byArea} color="#0d9488" />
        </Card>
        <Card title="Priority mix">
          <SimplePie data={r.byPriority.map((p) => ({ name: PRIORITY_LABELS[p.name as Priority] ?? p.name, value: p.value }))} />
        </Card>
        <Card
          title="Employee workload"
          description="Active tasks right now, plus complaints closed in the selected period. Raw counts don't reflect task difficulty."
          className="xl:col-span-2"
        >
          <WorkloadChart data={r.workload} />
        </Card>
        <Card
          title="Complaint map"
          description={`${r.points.length} of ${r.total} complaints have map coordinates. Colour = status; red ring = overdue.`}
          className="xl:col-span-2"
        >
          <ComplaintsMap points={r.points} />
        </Card>
      </div>
    </>
  );
}
