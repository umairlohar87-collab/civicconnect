import type { Metadata } from "next";
import Link from "next/link";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { runSlaCheck } from "@/lib/sla";
import { computeReport, parseFilters } from "@/lib/reports";
import { Card, PageHeader, StatCard } from "@/components/ui";
import { HBarChart, StatusDonut, TrendChart } from "@/components/charts";
import { fmtDays, fmtRelative } from "@/lib/format";
import { ROLES, ROLE_LABELS } from "@/lib/constants";

export const metadata: Metadata = { title: "System overview" };

export default async function AdminOverview() {
  const user = await requireUser(["SUPER_ADMIN"]);
  await runSlaCheck();
  const [r, usersByRole, depts, cats, escalations, recent] = await Promise.all([
    computeReport(user, parseFilters({})),
    db.user.groupBy({ by: ["role"], where: { isActive: true }, _count: true }),
    db.department.count({ where: { isActive: true } }),
    db.category.count({ where: { isActive: true } }),
    db.escalation.count({ where: { resolvedAt: null } }),
    db.auditLog.findMany({ include: { actor: { select: { fullName: true } } }, orderBy: { createdAt: "desc" }, take: 8 }),
  ]);

  return (
    <>
      <PageHeader title="System overview" description="System-wide administration and service performance (complaints from the last 6 months)." />
      <div className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        <StatCard label="Received (6 mo)" value={r.total} hint={`${r.thisMonth} this month`} href="/reports" />
        <StatCard label="Open" value={r.open} tone="warning" href="/complaints?view=open" />
        <StatCard label="Overdue" value={r.overdue} tone="danger" href="/complaints?view=overdue" />
        <StatCard label="Open escalations" value={escalations} href="/monitor/escalations" />
        <StatCard label="Avg. time to close" value={r.avgResolutionMs ? fmtDays(r.avgResolutionMs) : "—"} tone="success" />
        <StatCard label="Satisfaction" value={r.avgRating ? `${r.avgRating.toFixed(1)}/5` : "—"} hint={`${r.ratingCount} ratings`} />
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <Card title="Configuration">
          <ul className="space-y-2 text-sm">
            <li className="flex justify-between">
              <Link href="/admin/departments" className="text-blue-700 hover:underline">Active departments</Link>
              <span className="font-semibold tabular-nums">{depts}</span>
            </li>
            <li className="flex justify-between">
              <Link href="/admin/categories" className="text-blue-700 hover:underline">Active categories</Link>
              <span className="font-semibold tabular-nums">{cats}</span>
            </li>
            {ROLES.map((role) => (
              <li key={role} className="flex justify-between">
                <Link href={`/admin/users?role=${role}`} className="text-blue-700 hover:underline">{ROLE_LABELS[role]}s</Link>
                <span className="font-semibold tabular-nums">{usersByRole.find((u) => u.role === role)?._count ?? 0}</span>
              </li>
            ))}
          </ul>
        </Card>
        <Card title="Current status" className="xl:col-span-2">
          <StatusDonut data={r.byStatus} />
        </Card>
        <Card title="Received vs closed" className="xl:col-span-2">
          <TrendChart data={r.trend} />
        </Card>
        <Card title="Recent activity" actions={<Link href="/audit" className="text-sm text-blue-700 hover:underline">Audit log</Link>}>
          <ul className="space-y-2.5 text-sm">
            {recent.map((l) => (
              <li key={l.id}>
                <span className="font-mono text-xs text-slate-800">{l.action}</span>
                <p className="text-xs text-slate-500">
                  {l.actor?.fullName ?? "System"} · {fmtRelative(l.createdAt)}
                </p>
              </li>
            ))}
          </ul>
        </Card>
        <Card title="By department" className="xl:col-span-3">
          <HBarChart data={r.byDepartment} color="#7c3aed" />
        </Card>
      </div>
    </>
  );
}
