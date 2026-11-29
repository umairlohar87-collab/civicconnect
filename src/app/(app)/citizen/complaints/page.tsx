import type { Metadata } from "next";
import Link from "next/link";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { ComplaintTable } from "@/components/complaints";
import { PageHeader, buttonClass, inputClass } from "@/components/ui";
import { STATUSES, STATUS_SHORT } from "@/lib/constants";

export const metadata: Metadata = { title: "My complaints" };

export default async function MyComplaintsPage({ searchParams }: { searchParams: Promise<{ status?: string; q?: string }> }) {
  const user = await requireUser(["CITIZEN"]);
  const { status, q } = await searchParams;
  const rows = await db.complaint.findMany({
    where: {
      citizenId: user.id, // citizens only ever see their own records
      ...(status ? { status } : {}),
      ...(q ? { OR: [{ title: { contains: q } }, { trackingCode: { contains: q.toUpperCase() } }] } : {}),
    },
    include: { category: { select: { name: true } } },
    orderBy: { createdAt: "desc" },
  });

  return (
    <>
      <PageHeader
        title="My complaints"
        description="Every complaint you have submitted, with its current status."
        actions={
          <Link href="/citizen/complaints/new" className={buttonClass("primary")}>
            Submit complaint
          </Link>
        }
      />
      <form className="mb-4 flex flex-wrap gap-2">
        <input name="q" defaultValue={q ?? ""} placeholder="Search title or reference" className={`${inputClass} max-w-xs py-1.5`} />
        <select name="status" defaultValue={status ?? ""} className={`${inputClass} w-auto py-1.5`}>
          <option value="">All statuses</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {STATUS_SHORT[s]}
            </option>
          ))}
        </select>
        <button className={buttonClass("secondary", "sm")}>Filter</button>
      </form>
      <div className="rounded-lg border border-slate-200 bg-white shadow-sm">
        <ComplaintTable
          rows={rows}
          empty={
            <>
              You haven&apos;t submitted any complaints yet.{" "}
              <Link href="/citizen/complaints/new" className="text-blue-700 underline">
                Submit your first one
              </Link>
              .
            </>
          }
        />
      </div>
    </>
  );
}
