import type { Metadata } from "next";
import Link from "next/link";
import type { Prisma } from "@prisma/client";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { complaintScope } from "@/lib/rbac";
import { overdueWhere } from "@/lib/sla";
import { ComplaintFilters, ComplaintTable } from "@/components/complaints";
import { PageHeader, buttonClass } from "@/components/ui";
import { OPEN_STATUSES } from "@/lib/constants";

export const metadata: Metadata = { title: "Complaints" };

const PAGE_SIZE = 25;
const VIEWS = [
  { value: "queue", label: "Review queue" },
  { value: "open", label: "All open" },
  { value: "overdue", label: "Overdue" },
  { value: "duplicates", label: "Possible duplicates" },
  { value: "escalated", label: "Escalated" },
];
const VIEW_TITLES: Record<string, string> = {
  queue: "Review queue",
  open: "Open complaints",
  overdue: "Overdue complaints",
  duplicates: "Possible duplicates",
  escalated: "Escalated complaints",
};

type SP = Record<string, string | undefined>;

export default async function ComplaintsPage({ searchParams }: { searchParams: Promise<SP> }) {
  const user = await requireUser(["SUPER_ADMIN", "DEPT_ADMIN", "MONITOR"]);
  const sp = await searchParams;
  const page = Math.max(1, Number(sp.page) || 1);

  const filters: Prisma.ComplaintWhereInput[] = [complaintScope(user)];
  if (sp.q) {
    const q = sp.q.trim();
    filters.push({ OR: [{ trackingCode: { contains: q.toUpperCase() } }, { title: { contains: q } }, { addressText: { contains: q } }] });
  }
  if (sp.status) filters.push({ status: sp.status });
  if (sp.priority) filters.push({ priority: sp.priority });
  if (sp.categoryId) filters.push({ categoryId: sp.categoryId });
  if (sp.departmentId && user.role !== "DEPT_ADMIN") filters.push({ departmentId: sp.departmentId });
  if (sp.area) filters.push({ area: sp.area });
  if (sp.employeeId) filters.push({ assignments: { some: { employeeId: sp.employeeId, unassignedAt: null } } });
  switch (sp.view) {
    case "queue":
      filters.push({ status: { in: ["SUBMITTED", "UNDER_REVIEW", "REOPENED", "NEEDS_INFO"] } });
      break;
    case "open":
      filters.push({ status: { in: OPEN_STATUSES as string[] } });
      break;
    case "overdue":
      filters.push(overdueWhere());
      break;
    case "duplicates":
      filters.push({ possibleDuplicateOfId: { not: null }, status: { in: OPEN_STATUSES as string[] } });
      break;
    case "escalated":
      filters.push({ escalations: { some: { resolvedAt: null } } });
      break;
  }
  const where: Prisma.ComplaintWhereInput = { AND: filters };

  const [total, rows, categories, departments, employees] = await Promise.all([
    db.complaint.count({ where }),
    db.complaint.findMany({
      where,
      // Queue views put the oldest first (first-in, first-out); others newest first.
      orderBy: sp.view === "queue" || sp.view === "overdue" ? [{ dueAt: "asc" }] : [{ createdAt: "desc" }],
      skip: (page - 1) * PAGE_SIZE,
      take: PAGE_SIZE,
      include: {
        category: { select: { name: true } },
        department: { select: { name: true } },
        assignments: { where: { unassignedAt: null }, include: { employee: { include: { user: { select: { fullName: true } } } } } },
      },
    }),
    db.category.findMany({
      where: user.role === "DEPT_ADMIN" ? { departmentId: user.departmentId ?? "" } : {},
      select: { id: true, name: true },
      orderBy: { name: "asc" },
    }),
    user.role === "DEPT_ADMIN" ? Promise.resolve(undefined) : db.department.findMany({ select: { id: true, name: true }, orderBy: { name: "asc" } }),
    db.employee.findMany({
      where: { isActive: true, user: { role: "EMPLOYEE" }, ...(user.role === "DEPT_ADMIN" ? { departmentId: user.departmentId ?? "" } : {}) },
      include: { user: { select: { fullName: true } } },
    }),
  ]);

  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const link = (p: number) => `?${new URLSearchParams({ ...Object.fromEntries(Object.entries(sp).filter(([, v]) => v)), page: String(p) } as Record<string, string>)}`;

  return (
    <>
      <PageHeader
        title={VIEW_TITLES[sp.view ?? ""] ?? (sp.status === "RESOLVED" ? "Awaiting verification" : "Complaints")}
        description={
          user.role === "DEPT_ADMIN"
            ? `Complaints routed to ${user.departmentName}.`
            : "All complaints across departments."
        }
        actions={
          <a
            href={`/api/reports/export?${new URLSearchParams({
              from: "2000-01-01",
              ...(sp.categoryId ? { categoryId: sp.categoryId } : {}),
              ...(sp.departmentId ? { departmentId: sp.departmentId } : {}),
              ...(sp.area ? { area: sp.area } : {}),
            })}`}
            className={buttonClass("secondary", "sm")}
            title="Exports all complaints matching the category / department / area filters"
          >
            Export CSV
          </a>
        }
      />
      <ComplaintFilters
        values={sp}
        categories={categories}
        departments={departments}
        employees={employees.map((e) => ({ id: e.id, name: e.user.fullName }))}
        views={VIEWS}
      />
      <div className="rounded-lg border border-slate-200 bg-white shadow-sm">
        <ComplaintTable
          rows={rows.map((r) => ({ ...r, assignee: r.assignments[0]?.employee.user.fullName ?? null }))}
          showDepartment={user.role !== "DEPT_ADMIN"}
          showAssignee
          empty="No complaints match these filters."
        />
      </div>
      <div className="mt-4 flex items-center justify-between text-sm text-slate-600">
        <p>
          {total} complaint{total === 1 ? "" : "s"} · page {page} of {pages}
        </p>
        <div className="flex gap-2">
          {page > 1 && (
            <Link href={link(page - 1)} className={buttonClass("secondary", "sm")}>
              ← Previous
            </Link>
          )}
          {page < pages && (
            <Link href={link(page + 1)} className={buttonClass("secondary", "sm")}>
              Next →
            </Link>
          )}
        </div>
      </div>
    </>
  );
}
