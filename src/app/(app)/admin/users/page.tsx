import type { Metadata } from "next";
import Link from "next/link";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { ActionForm, Field, SubmitButton } from "@/components/forms";
import { Card, PageHeader, Table, buttonClass, inputClass, td } from "@/components/ui";
import { createUserAction, updateUserAction } from "@/app/actions/admin";
import { ROLES, ROLE_LABELS, type Role } from "@/lib/constants";
import { fmtDate } from "@/lib/format";

export const metadata: Metadata = { title: "Users" };

export default async function UsersPage({ searchParams }: { searchParams: Promise<{ role?: string; q?: string }> }) {
  const me = await requireUser(["SUPER_ADMIN"]);
  const { role, q } = await searchParams;
  const [users, departments] = await Promise.all([
    db.user.findMany({
      where: {
        ...(role ? { role } : {}),
        ...(q ? { OR: [{ fullName: { contains: q } }, { email: { contains: q.toLowerCase() } }] } : {}),
      },
      include: { employee: { include: { department: { select: { name: true } } } }, _count: { select: { complaints: true } } },
      orderBy: [{ role: "asc" }, { fullName: "asc" }],
      take: 300,
    }),
    db.department.findMany({ where: { isActive: true }, select: { id: true, name: true }, orderBy: { name: "asc" } }),
  ]);
  const roleOptions = ROLES.map((r) => ({ value: r, label: ROLE_LABELS[r] }));
  const deptOptions = departments.map((d) => ({ value: d.id, label: d.name }));

  return (
    <>
      <PageHeader title="Users" description="Create staff accounts, change roles and deactivate accounts. Deactivation is soft: history is kept." />

      <Card title="Create staff account" className="mb-6">
        <ActionForm action={createUserAction} className="grid gap-3 md:grid-cols-3">
          <Field label="Full name" name="fullName" required />
          <Field label="Email" name="email" type="email" required />
          <Field label="Phone" name="phone" />
          <Field as="select" label="Role" name="role" options={roleOptions} defaultValue="EMPLOYEE" required />
          <Field as="select" label="Department" name="departmentId" options={deptOptions} placeholder="— (not department staff)" hint="Required for department admins and field employees." />
          <Field label="Job title" name="jobTitle" placeholder="e.g. Field Technician" />
          <Field label="Initial password" name="password" type="password" required hint="Share securely; the user can change it under Profile." />
          <div className="flex items-end">
            <SubmitButton>Create account</SubmitButton>
          </div>
        </ActionForm>
      </Card>

      <form className="mb-3 flex flex-wrap gap-2">
        <input name="q" defaultValue={q ?? ""} placeholder="Search name or email" className={`${inputClass} max-w-xs py-1.5`} />
        <select name="role" defaultValue={role ?? ""} className={`${inputClass} w-auto py-1.5`}>
          <option value="">All roles</option>
          {ROLES.map((r) => (
            <option key={r} value={r}>
              {ROLE_LABELS[r]}
            </option>
          ))}
        </select>
        <button className={buttonClass("secondary", "sm")}>Filter</button>
        <Link href="/admin/users" className={buttonClass("ghost", "sm")}>
          Reset
        </Link>
      </form>

      <Card bodyClassName="p-0">
        <Table head={["User", "Role", "Department", "Status", "Created", "Edit"]}>
          {users.map((u) => (
            <tr key={u.id} className="align-top hover:bg-slate-50">
              <td className={td}>
                <p className="font-medium text-slate-900">{u.fullName}</p>
                <p className="text-xs text-slate-500">{u.email}</p>
              </td>
              <td className={td}>
                {ROLE_LABELS[u.role as Role]}
                {u.role === "CITIZEN" && <span className="block text-xs text-slate-500">{u._count.complaints} complaints</span>}
              </td>
              <td className={td}>
                {u.employee?.isActive ? (
                  <>
                    {u.employee.department.name}
                    <span className="block text-xs text-slate-500">{u.employee.jobTitle}</span>
                  </>
                ) : (
                  <span className="text-slate-400">—</span>
                )}
              </td>
              <td className={td}>{u.isActive ? <span className="text-emerald-700">Active</span> : <span className="text-red-700">Deactivated</span>}</td>
              <td className={td}>{fmtDate(u.createdAt)}</td>
              <td className="px-3 py-2.5">
                <details className="group">
                  <summary className="cursor-pointer text-sm text-blue-700 hover:underline">Edit</summary>
                  <ActionForm action={updateUserAction} className="mt-2 w-72 space-y-2 rounded-md border border-slate-200 bg-slate-50 p-3" resetOnSuccess={false}>
                    <input type="hidden" name="id" value={u.id} />
                    <Field as="select" label="Role" name="role" options={roleOptions} defaultValue={u.role} />
                    <Field as="select" label="Department" name="departmentId" options={deptOptions} defaultValue={u.employee?.departmentId ?? ""} placeholder="—" />
                    <Field label="Job title" name="jobTitle" defaultValue={u.employee?.jobTitle ?? ""} />
                    <label className="flex items-center gap-2 text-sm">
                      <input type="checkbox" name="isActive" defaultChecked={u.isActive} disabled={u.id === me.id} />
                      Account active
                      {u.id === me.id && <input type="hidden" name="isActive" value="on" />}
                    </label>
                    <SubmitButton size="sm">Save</SubmitButton>
                  </ActionForm>
                </details>
              </td>
            </tr>
          ))}
        </Table>
      </Card>
    </>
  );
}
