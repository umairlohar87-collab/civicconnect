// MIS / DSS reporting (Section 10 dashboard metrics).
// Every metric documents its definition so the UI can state how it is
// calculated (avoid misleading analytics).

import type { Prisma } from "@prisma/client";
import { db } from "./db";
import type { CurrentUser } from "./auth";
import { complaintScope } from "./rbac";
import { isOverdue, overdueWhere } from "./sla";
import { isoDay } from "./format";
import { OPEN_STATUSES, STATUSES, STATUS_SHORT, type Status } from "./constants";

export type ReportFilters = {
  from: Date;
  to: Date;
  departmentId?: string;
  categoryId?: string;
  area?: string;
};

export function parseFilters(sp: Record<string, string | string[] | undefined>): ReportFilters {
  const get = (k: string) => (typeof sp[k] === "string" ? (sp[k] as string) : undefined);
  const now = new Date();
  const defFrom = new Date(now.getFullYear(), now.getMonth() - 5, 1);
  const from = get("from") ? new Date(`${get("from")}T00:00:00`) : defFrom;
  const to = get("to") ? new Date(`${get("to")}T23:59:59`) : now;
  return {
    from: Number.isNaN(from.getTime()) ? defFrom : from,
    to: Number.isNaN(to.getTime()) ? now : to,
    departmentId: get("departmentId") || undefined,
    categoryId: get("categoryId") || undefined,
    area: get("area") || undefined,
  };
}

export function filterQuery(f: ReportFilters): string {
  const p = new URLSearchParams({ from: isoDay(f.from), to: isoDay(f.to) });
  if (f.departmentId) p.set("departmentId", f.departmentId);
  if (f.categoryId) p.set("categoryId", f.categoryId);
  if (f.area) p.set("area", f.area);
  return p.toString();
}

/** Scope + dimension filters, without the date range. */
function baseWhere(user: CurrentUser, f: ReportFilters): Prisma.ComplaintWhereInput {
  return {
    AND: [
      complaintScope(user),
      f.departmentId ? { departmentId: f.departmentId } : {},
      f.categoryId ? { categoryId: f.categoryId } : {},
      f.area ? { area: f.area } : {},
    ],
  };
}

export function reportWhere(user: CurrentUser, f: ReportFilters): Prisma.ComplaintWhereInput {
  return { AND: [baseWhere(user, f), { createdAt: { gte: f.from, lte: f.to } }] };
}

function countBy<T>(items: T[], key: (t: T) => string): { name: string; value: number }[] {
  const m = new Map<string, number>();
  for (const i of items) m.set(key(i), (m.get(key(i)) ?? 0) + 1);
  return [...m.entries()].map(([name, value]) => ({ name, value })).sort((a, b) => b.value - a.value);
}

export async function computeReport(user: CurrentUser, f: ReportFilters) {
  const now = new Date();
  const monthStart = new Date(now.getFullYear(), now.getMonth(), 1);

  const [rows, thisMonth, overdueRows, oldestOpen, feedback, workload] = await Promise.all([
    db.complaint.findMany({
      where: reportWhere(user, f),
      select: {
        id: true,
        trackingCode: true,
        title: true,
        status: true,
        priority: true,
        area: true,
        createdAt: true,
        closedAt: true,
        dueAt: true,
        latitude: true,
        longitude: true,
        category: { select: { name: true } },
        department: { select: { name: true } },
      },
    }),
    db.complaint.count({ where: { AND: [baseWhere(user, f), { createdAt: { gte: monthStart } }] } }),
    db.complaint.count({ where: { AND: [baseWhere(user, f), overdueWhere(now)] } }),
    db.complaint.findFirst({
      where: { AND: [baseWhere(user, f), { status: { in: OPEN_STATUSES as string[] } }] },
      orderBy: { createdAt: "asc" },
      select: { createdAt: true, trackingCode: true, id: true },
    }),
    db.feedback.aggregate({
      where: { complaint: reportWhere(user, f) },
      _avg: { rating: true },
      _count: true,
    }),
    employeeWorkload(user, f),
  ]);

  const total = rows.length;
  const rejected = rows.filter((r) => r.status === "REJECTED").length;
  const resolved = rows.filter((r) => r.status === "RESOLVED" || r.status === "CLOSED").length;
  const closed = rows.filter((r) => r.status === "CLOSED" && r.closedAt);
  const open = rows.filter((r) => OPEN_STATUSES.includes(r.status as Status)).length;
  const denominator = total - rejected;
  const avgResolutionMs = closed.length
    ? closed.reduce((s, r) => s + (r.closedAt!.getTime() - r.createdAt.getTime()), 0) / closed.length
    : null;

  // Monthly trend: received (by createdAt) vs closed (by closedAt) within range.
  const months: { key: string; label: string; received: number; closed: number }[] = [];
  const cursor = new Date(f.from.getFullYear(), f.from.getMonth(), 1);
  while (cursor <= f.to && months.length < 36) {
    months.push({
      key: `${cursor.getFullYear()}-${cursor.getMonth()}`,
      label: cursor.toLocaleString("en-GB", { month: "short", year: "2-digit" }),
      received: 0,
      closed: 0,
    });
    cursor.setMonth(cursor.getMonth() + 1);
  }
  const mIdx = new Map(months.map((m, i) => [m.key, i]));
  for (const r of rows) {
    const i = mIdx.get(`${r.createdAt.getFullYear()}-${r.createdAt.getMonth()}`);
    if (i !== undefined) months[i].received++;
    if (r.closedAt) {
      const j = mIdx.get(`${r.closedAt.getFullYear()}-${r.closedAt.getMonth()}`);
      if (j !== undefined) months[j].closed++;
    }
  }

  return {
    total,
    thisMonth,
    open,
    resolved,
    rejected,
    resolutionRate: denominator > 0 ? resolved / denominator : null,
    resolutionDenominator: denominator,
    avgResolutionMs,
    closedCount: closed.length,
    overdue: overdueRows,
    oldestOpen,
    oldestOpenAgeDays: oldestOpen ? Math.floor((now.getTime() - oldestOpen.createdAt.getTime()) / 86400000) : null,
    avgRating: feedback._avg.rating,
    ratingCount: feedback._count,
    byStatus: STATUSES.map((s) => ({ name: STATUS_SHORT[s], status: s, value: rows.filter((r) => r.status === s).length })),
    byCategory: countBy(rows, (r) => r.category.name),
    byDepartment: countBy(rows, (r) => r.department.name),
    byArea: countBy(rows, (r) => r.area),
    byPriority: countBy(rows, (r) => r.priority),
    trend: months,
    workload,
    points: rows
      .filter((r) => r.latitude != null && r.longitude != null)
      .map((r) => ({
        id: r.id,
        lat: r.latitude!,
        lng: r.longitude!,
        title: r.title,
        trackingCode: r.trackingCode,
        status: r.status,
        category: r.category.name,
        overdue: isOverdue(r, now),
      })),
  };
}

export type Report = Awaited<ReturnType<typeof computeReport>>;

/** Active (assigned / in-progress) tasks and completed tasks per field employee. */
export async function employeeWorkload(user: CurrentUser, f: ReportFilters) {
  const deptFilter = user.role === "DEPT_ADMIN" ? user.departmentId ?? "__none__" : f.departmentId;
  const employees = await db.employee.findMany({
    where: { isActive: true, user: { role: "EMPLOYEE", isActive: true }, ...(deptFilter ? { departmentId: deptFilter } : {}) },
    include: {
      user: { select: { fullName: true } },
      department: { select: { name: true } },
      assignments: {
        select: { unassignedAt: true, complaint: { select: { status: true, closedAt: true } } },
      },
    },
  });
  return employees
    .map((e) => ({
      id: e.id,
      name: e.user.fullName,
      department: e.department.name,
      active: e.assignments.filter((a) => !a.unassignedAt && ["ASSIGNED", "IN_PROGRESS", "RESOLVED"].includes(a.complaint.status)).length,
      completed: e.assignments.filter(
        (a) => a.complaint.status === "CLOSED" && a.complaint.closedAt && a.complaint.closedAt >= f.from && a.complaint.closedAt <= f.to,
      ).length,
    }))
    .sort((a, b) => b.active - a.active);
}

/** Department comparison for monitoring officers — includes workload context. */
export async function departmentComparison(f: ReportFilters) {
  const now = new Date();
  const depts = await db.department.findMany({ where: { isActive: true }, orderBy: { name: "asc" } });
  const out = [];
  for (const d of depts) {
    const rows = await db.complaint.findMany({
      where: { departmentId: d.id, createdAt: { gte: f.from, lte: f.to } },
      select: { status: true, createdAt: true, closedAt: true, dueAt: true, feedback: { select: { rating: true } } },
    });
    const closed = rows.filter((r) => r.status === "CLOSED" && r.closedAt);
    const ratings = rows.flatMap((r) => r.feedback.map((x) => x.rating));
    const staff = await db.employee.count({ where: { departmentId: d.id, isActive: true, user: { role: "EMPLOYEE", isActive: true } } });
    out.push({
      id: d.id,
      name: d.name,
      received: rows.length,
      open: rows.filter((r) => OPEN_STATUSES.includes(r.status as Status)).length,
      closed: closed.length,
      overdue: rows.filter((r) => isOverdue(r, now)).length,
      avgDays: closed.length
        ? closed.reduce((s, r) => s + (r.closedAt!.getTime() - r.createdAt.getTime()), 0) / closed.length / 86400000
        : null,
      avgRating: ratings.length ? ratings.reduce((a, b) => a + b, 0) / ratings.length : null,
      staff,
      perStaff: staff ? rows.length / staff : null,
    });
  }
  return out;
}
