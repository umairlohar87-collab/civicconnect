import type { Metadata } from "next";
import Link from "next/link";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { fmtDate } from "@/lib/format";
import { Card, PageHeader, StatCard, Table, buttonClass, td } from "@/components/ui";

export const metadata: Metadata = { title: "Citizen feedback" };

export default async function FeedbackPage({ searchParams }: { searchParams: Promise<{ rating?: string }> }) {
  await requireUser(["MONITOR", "SUPER_ADMIN"]);
  const { rating } = await searchParams;
  const r = Number(rating);
  const [rows, dist] = await Promise.all([
    db.feedback.findMany({
      where: r >= 1 && r <= 5 ? { rating: r } : {},
      include: {
        complaint: { select: { id: true, trackingCode: true, title: true, reopenCount: true, category: { select: { name: true } }, department: { select: { name: true } } } },
      },
      orderBy: { createdAt: "desc" },
      take: 200,
    }),
    db.feedback.groupBy({ by: ["rating"], _count: true }),
  ]);
  const total = dist.reduce((a, d) => a + d._count, 0);
  const avg = total ? dist.reduce((a, d) => a + d.rating * d._count, 0) / total : null;

  return (
    <>
      <PageHeader title="Citizen feedback" description="Ratings and comments given after complaints were closed. Citizen names are not shown." />
      <div className="mb-6 grid grid-cols-3 gap-4 md:grid-cols-7">
        <StatCard label="Average" value={avg ? avg.toFixed(2) : "—"} hint={`${total} ratings`} />
        <StatCard label="Reopened after closure" value={rows.filter((f) => f.complaint.reopenCount > 0).length} hint="in listed feedback" />
        {[5, 4, 3, 2, 1].map((n) => (
          <StatCard key={n} label={`${n}★`} value={dist.find((d) => d.rating === n)?._count ?? 0} href={`?rating=${n}`} tone={n <= 2 ? "danger" : "default"} />
        ))}
      </div>
      {rating && (
        <Link href="?" className={`${buttonClass("secondary", "sm")} mb-3`}>
          Clear filter
        </Link>
      )}
      <Card bodyClassName="p-0">
        <Table head={["Date", "Complaint", "Department", "Rating", "Comment"]}>
          {rows.map((f) => (
            <tr key={f.id} className="align-top hover:bg-slate-50">
              <td className={td}>{fmtDate(f.createdAt)}</td>
              <td className={td}>
                <Link href={`/complaints/${f.complaint.id}`} className="font-mono text-xs font-semibold text-blue-700 hover:underline">
                  {f.complaint.trackingCode}
                </Link>
                <p className="max-w-[16rem] truncate text-xs text-slate-600">
                  {f.complaint.category.name} · {f.complaint.title}
                </p>
              </td>
              <td className={td}>{f.complaint.department.name}</td>
              <td className={`${td} text-amber-600`}>
                {"★".repeat(f.rating)}
                <span className="text-slate-300">{"★".repeat(5 - f.rating)}</span>
              </td>
              <td className="max-w-md px-3 py-2.5 text-slate-700">{f.comment ?? <span className="text-slate-400">—</span>}</td>
            </tr>
          ))}
        </Table>
      </Card>
    </>
  );
}
