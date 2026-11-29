import type { Metadata } from "next";
import Link from "next/link";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { Card, PageHeader, Table, td } from "@/components/ui";
import { fmtDate } from "@/lib/format";
import { isOverdue } from "@/lib/sla";

export const metadata: Metadata = { title: "Employees" };

export default async function DepartmentEmployeesPage() {
  const user = await requireUser(["DEPT_ADMIN"]);
  const employees = await db.employee.findMany({
    where: { departmentId: user.departmentId ?? "__none__", user: { role: "EMPLOYEE" } },
    include: {
      user: { select: { fullName: true, email: true, phone: true, isActive: true } },
      assignments: { include: { complaint: { select: { status: true, dueAt: true, closedAt: true } } } },
    },
    orderBy: { user: { fullName: "asc" } },
  });
  const now = new Date();

  return (
    <>
      <PageHeader
        title="Field employees"
        description={`Staff in ${user.departmentName}. Workload context helps balance assignments — avoid judging staff by raw counts alone.`}
      />
      <Card bodyClassName="p-0">
        <Table head={["Employee", "Job title", "Contact", "Active tasks", "Overdue tasks", "Closed (total)", "Status", ""]}>
          {employees.map((e) => {
            const active = e.assignments.filter((a) => !a.unassignedAt && ["ASSIGNED", "IN_PROGRESS", "RESOLVED"].includes(a.complaint.status));
            const overdue = active.filter((a) => isOverdue(a.complaint, now)).length;
            const closed = e.assignments.filter((a) => a.complaint.status === "CLOSED").length;
            const lastClosed = e.assignments.map((a) => a.complaint.closedAt).filter(Boolean).sort((a, b) => b!.getTime() - a!.getTime())[0];
            const available = e.isActive && e.user.isActive;
            return (
              <tr key={e.id} className="hover:bg-slate-50">
                <td className={`${td} font-medium text-slate-900`}>{e.user.fullName}</td>
                <td className={td}>{e.jobTitle}</td>
                <td className={td}>
                  <span className="text-xs">{e.user.email}</span>
                  {e.user.phone && <span className="block text-xs text-slate-500">{e.user.phone}</span>}
                </td>
                <td className={`${td} tabular-nums`}>{active.length}</td>
                <td className={`${td} tabular-nums ${overdue ? "font-semibold text-red-700" : ""}`}>{overdue}</td>
                <td className={`${td} tabular-nums`}>
                  {closed}
                  {lastClosed && <span className="block text-xs text-slate-500">last {fmtDate(lastClosed)}</span>}
                </td>
                <td className={td}>
                  {available ? <span className="text-emerald-700">Active</span> : <span className="text-slate-400">Inactive</span>}
                </td>
                <td className={td}>
                  <Link href={`/complaints?employeeId=${e.id}`} className="text-sm text-blue-700 hover:underline">
                    View tasks
                  </Link>
                </td>
              </tr>
            );
          })}
        </Table>
      </Card>
    </>
  );
}
