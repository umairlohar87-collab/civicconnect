import type { Metadata } from "next";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { ActionForm, Field, SubmitButton } from "@/components/forms";
import { Card, PageHeader, PriorityBadge, Table, td } from "@/components/ui";
import { saveCategoryAction, toggleCategoryAction } from "@/app/actions/admin";
import { PRIORITIES, PRIORITY_LABELS } from "@/lib/constants";

export const metadata: Metadata = { title: "Categories & routing" };

function CategoryFields({
  departments,
  c,
}: {
  departments: { value: string; label: string }[];
  c?: { name: string; description: string | null; departmentId: string; defaultPriority: string; slaDays: number; requiresEvidence: boolean; keywords: string };
}) {
  return (
    <>
      <Field label="Name" name="name" defaultValue={c?.name} required />
      <Field as="select" label="Responsible department (routing)" name="departmentId" options={departments} defaultValue={c?.departmentId} placeholder="Select…" required />
      <Field as="select" label="Default priority" name="defaultPriority" options={PRIORITIES.map((p) => ({ value: p, label: PRIORITY_LABELS[p] }))} defaultValue={c?.defaultPriority ?? "MEDIUM"} />
      <Field label="Target resolution (days)" name="slaDays" type="number" min={1} max={365} defaultValue={c?.slaDays ?? 7} required />
      <Field label="Description" name="description" defaultValue={c?.description ?? ""} />
      <Field label="Suggestion keywords" name="keywords" defaultValue={c?.keywords ?? ""} hint="Comma-separated; used to suggest this category." />
      <label className="flex items-center gap-2 self-end pb-2 text-sm">
        <input type="checkbox" name="requiresEvidence" defaultChecked={c?.requiresEvidence} />
        Require photo evidence to resolve
      </label>
    </>
  );
}

export default async function CategoriesPage() {
  await requireUser(["SUPER_ADMIN"]);
  const [cats, depts] = await Promise.all([
    db.category.findMany({
      include: { department: { select: { name: true, isActive: true } }, _count: { select: { complaints: true } } },
      orderBy: { name: "asc" },
    }),
    db.department.findMany({ where: { isActive: true }, select: { id: true, name: true }, orderBy: { name: "asc" } }),
  ]);
  const deptOptions = depts.map((d) => ({ value: d.id, label: d.name }));

  return (
    <>
      <PageHeader
        title="Categories & routing"
        description="Each category routes new complaints to exactly one responsible department. Changing the mapping affects new complaints only; existing ones keep their department."
      />
      <Card title="Add category" className="mb-6">
        <ActionForm action={saveCategoryAction} className="grid gap-3 md:grid-cols-3">
          <CategoryFields departments={deptOptions} />
          <div>
            <SubmitButton>Add category</SubmitButton>
          </div>
        </ActionForm>
      </Card>
      <Card bodyClassName="p-0">
        <Table head={["Category", "Routed to", "Default priority", "Target", "Evidence", "Complaints", "Status", ""]}>
          {cats.map((c) => (
            <tr key={c.id} className="align-top hover:bg-slate-50">
              <td className={td}>
                <p className="font-medium text-slate-900">{c.name}</p>
                <p className="max-w-xs truncate text-xs text-slate-500">{c.description}</p>
              </td>
              <td className={td}>{c.department.name}</td>
              <td className={td}>
                <PriorityBadge priority={c.defaultPriority} />
              </td>
              <td className={td}>{c.slaDays} days</td>
              <td className={td}>{c.requiresEvidence ? "Required" : "Optional"}</td>
              <td className={`${td} tabular-nums`}>{c._count.complaints}</td>
              <td className={td}>
                <ActionForm action={toggleCategoryAction}>
                  <input type="hidden" name="id" value={c.id} />
                  <SubmitButton variant={c.isActive ? "secondary" : "success"} size="sm">
                    {c.isActive ? "Active · deactivate" : "Inactive · activate"}
                  </SubmitButton>
                </ActionForm>
              </td>
              <td className="px-3 py-2.5">
                <details>
                  <summary className="cursor-pointer text-sm text-blue-700 hover:underline">Edit</summary>
                  <ActionForm action={saveCategoryAction} className="mt-2 grid w-[28rem] gap-2 rounded-md border border-slate-200 bg-slate-50 p-3" resetOnSuccess={false}>
                    <input type="hidden" name="id" value={c.id} />
                    <CategoryFields departments={deptOptions} c={c} />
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
