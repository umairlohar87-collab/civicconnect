import type { Metadata } from "next";
import Link from "next/link";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { isOverdue } from "@/lib/sla";
import { fmtDate } from "@/lib/format";
import { EmptyState, OverdueBadge, PageHeader, PriorityBadge, StatCard, StatusBadge } from "@/components/ui";

export const metadata: Metadata = { title: "My tasks" };

const PRIORITY_RANK: Record<string, number> = { URGENT: 0, HIGH: 1, MEDIUM: 2, LOW: 3 };

export default async function EmployeeTasksPage() {
  const user = await requireUser(["EMPLOYEE"]);
  const tasks = await db.complaint.findMany({
    where: {
      assignments: { some: { employeeId: user.employeeId ?? "__none__", unassignedAt: null } },
      status: { in: ["ASSIGNED", "IN_PROGRESS", "RESOLVED"] },
    },
    include: { category: { select: { name: true } }, _count: { select: { workUpdates: true } } },
  });
  const now = new Date();
  // Sort: overdue first, then by priority, then by due date.
  tasks.sort(
    (a, b) =>
      Number(isOverdue(b, now)) - Number(isOverdue(a, now)) ||
      PRIORITY_RANK[a.priority] - PRIORITY_RANK[b.priority] ||
      (a.dueAt?.getTime() ?? Infinity) - (b.dueAt?.getTime() ?? Infinity),
  );
  const todo = tasks.filter((t) => t.status !== "RESOLVED");
  const waiting = tasks.filter((t) => t.status === "RESOLVED");

  return (
    <>
      <PageHeader title="My tasks" description={`Complaints assigned to you in ${user.departmentName ?? "your department"}.`} />
      <div className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-4">
        <StatCard label="New (to accept)" value={todo.filter((t) => t.status === "ASSIGNED").length} />
        <StatCard label="In progress" value={todo.filter((t) => t.status === "IN_PROGRESS").length} />
        <StatCard label="Overdue" value={todo.filter((t) => isOverdue(t, now)).length} tone="danger" />
        <StatCard label="Awaiting verification" value={waiting.length} tone="warning" />
      </div>

      {todo.length === 0 ? (
        <EmptyState title="No open tasks">New assignments will appear here and in your notifications.</EmptyState>
      ) : (
        <ul className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {todo.map((t) => {
            const overdue = isOverdue(t, now);
            return (
              <li key={t.id}>
                <Link
                  href={`/complaints/${t.id}`}
                  className={`block h-full rounded-lg border bg-white p-4 shadow-sm transition hover:shadow ${overdue ? "border-red-300" : "border-slate-200 hover:border-blue-300"}`}
                >
                  <div className="flex flex-wrap items-center gap-1.5">
                    <StatusBadge status={t.status} />
                    <PriorityBadge priority={t.priority} />
                    {overdue && <OverdueBadge />}
                  </div>
                  <p className="mt-2 font-semibold text-slate-900">{t.title}</p>
                  <p className="mt-1 text-sm text-slate-600">
                    {t.area} · {t.addressText}
                  </p>
                  <div className="mt-3 flex justify-between text-xs text-slate-500">
                    <span className="font-mono">{t.trackingCode}</span>
                    <span className={overdue ? "font-semibold text-red-700" : ""}>Due {fmtDate(t.dueAt)}</span>
                  </div>
                  <p className="mt-1 text-xs text-slate-500">
                    {t.category.name} · {t._count.workUpdates} update{t._count.workUpdates === 1 ? "" : "s"}
                  </p>
                </Link>
              </li>
            );
          })}
        </ul>
      )}

      {waiting.length > 0 && (
        <div className="mt-8">
          <h2 className="mb-3 text-sm font-semibold text-slate-900">Submitted — awaiting verification</h2>
          <ul className="space-y-2">
            {waiting.map((t) => (
              <li key={t.id}>
                <Link href={`/complaints/${t.id}`} className="flex items-center justify-between rounded-md border border-slate-200 bg-white px-4 py-2.5 text-sm hover:bg-slate-50">
                  <span>
                    <span className="font-mono text-xs text-slate-500">{t.trackingCode}</span> {t.title}
                  </span>
                  <StatusBadge status={t.status} />
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  );
}
