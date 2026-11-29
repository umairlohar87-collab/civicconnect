import type { Metadata } from "next";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { getNumberSetting } from "@/lib/settings";
import { PageHeader } from "@/components/ui";
import { ComplaintForm } from "./ComplaintForm";

export const metadata: Metadata = { title: "Submit a complaint" };

export default async function NewComplaintPage() {
  await requireUser(["CITIZEN"]);
  const [categories, maxUploadMB] = await Promise.all([
    db.category.findMany({
      where: { isActive: true, department: { isActive: true } },
      include: { department: { select: { name: true } } },
      orderBy: { name: "asc" },
    }),
    getNumberSetting("maxUploadMB"),
  ]);
  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title="Submit a complaint" description="Your complaint is routed automatically to the responsible department." />
      <ComplaintForm
        maxUploadMB={maxUploadMB}
        categories={categories.map((c) => ({
          id: c.id,
          name: c.name,
          description: c.description,
          keywords: c.keywords,
          departmentName: c.department.name,
        }))}
      />
    </div>
  );
}
