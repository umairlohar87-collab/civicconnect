import type { Metadata } from "next";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { ActionForm, Field, SubmitButton } from "@/components/forms";
import { Card, PageHeader } from "@/components/ui";
import { saveDepartmentAction, toggleDepartmentAction } from "@/app/actions/admin";

export const metadata: Metadata = { title: "Departments" };

export default async function DepartmentsPage() {
  await requireUser(["SUPER_ADMIN"]);
  const depts = await db.department.findMany({
    include: {
      categories: { select: { name: true, isActive: true } },
      _count: { select: { complaints: true, employees: { where: { isActive: true } } } },
    },
    orderBy: { name: "asc" },
  });

  return (
    <>
      <PageHeader title="Departments" description="Service departments that receive routed complaints. Departments with history are deactivated, never deleted." />
      <Card title="Add department" className="mb-6">
        <ActionForm action={saveDepartmentAction} className="grid gap-3 md:grid-cols-3">
          <Field label="Name" name="name" required />
          <Field label="Description" name="description" />
          <Field label="Contact details" name="contactDetails" />
          <div>
            <SubmitButton>Add department</SubmitButton>
          </div>
        </ActionForm>
      </Card>
      <div className="grid gap-4 lg:grid-cols-2">
        {depts.map((d) => (
          <Card
            key={d.id}
            title={
              <span className={d.isActive ? "" : "text-slate-400 line-through"}>
                {d.name}
              </span>
            }
            description={`${d._count.complaints} complaints · ${d._count.employees} staff · ${d.categories.filter((c) => c.isActive).length} active categories`}
            actions={
              <ActionForm action={toggleDepartmentAction} confirm={d.isActive ? `Deactivate ${d.name}?` : undefined}>
                <input type="hidden" name="id" value={d.id} />
                <SubmitButton variant={d.isActive ? "secondary" : "success"} size="sm">
                  {d.isActive ? "Deactivate" : "Activate"}
                </SubmitButton>
              </ActionForm>
            }
          >
            <p className="text-sm text-slate-600">{d.description}</p>
            {d.contactDetails && <p className="mt-1 text-xs text-slate-500">{d.contactDetails}</p>}
            <p className="mt-2 text-xs text-slate-500">
              Categories: {d.categories.map((c) => c.name).join(", ") || "none"}
            </p>
            <details className="mt-3">
              <summary className="cursor-pointer text-sm text-blue-700 hover:underline">Edit</summary>
              <ActionForm action={saveDepartmentAction} className="mt-3 space-y-3" resetOnSuccess={false}>
                <input type="hidden" name="id" value={d.id} />
                <Field label="Name" name="name" defaultValue={d.name} required />
                <Field as="textarea" label="Description" name="description" rows={2} defaultValue={d.description ?? ""} />
                <Field label="Contact details" name="contactDetails" defaultValue={d.contactDetails ?? ""} />
                <SubmitButton size="sm">Save</SubmitButton>
              </ActionForm>
            </details>
          </Card>
        ))}
      </div>
    </>
  );
}
