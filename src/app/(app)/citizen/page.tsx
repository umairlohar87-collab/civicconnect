import type { Metadata } from "next";
import Link from "next/link";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { Card, PageHeader, StatCard, buttonClass } from "@/components/ui";
import { ComplaintTable } from "@/components/complaints";
import { fmtRelative } from "@/lib/format";
import { OPEN_STATUSES } from "@/lib/constants";

export const metadata: Metadata = { title: "Citizen dashboard" };

export default async function CitizenDashboard() {
  const user = await requireUser(["CITIZEN"]);
  const [total, open, closed, needsInfo, toRate, recent, notes] = await Promise.all([
    db.complaint.count({ where: { citizenId: user.id } }),
    db.complaint.count({ where: { citizenId: user.id, status: { in: OPEN_STATUSES as string[] } } }),
    db.complaint.count({ where: { citizenId: user.id, status: "CLOSED" } }),
    db.complaint.findMany({ where: { citizenId: user.id, status: "NEEDS_INFO" }, select: { id: true, trackingCode: true, title: true } }),
    db.complaint.findMany({
      where: { citizenId: user.id, status: "CLOSED", feedback: { none: {} } },
      select: { id: true, trackingCode: true, title: true },
      take: 5,
    }),
    db.complaint.findMany({
      where: { citizenId: user.id },
      include: { category: { select: { name: true } } },
      orderBy: { updatedAt: "desc" },
      take: 5,
    }),
    db.notification.findMany({ where: { userId: user.id }, orderBy: { createdAt: "desc" }, take: 5 }),
  ]);

  return (
    <>
      <PageHeader
        title={`Welcome, ${user.fullName.split(" ")[0]}`}
        description="Report public-service problems and follow them to resolution."
        actions={
          <Link href="/citizen/complaints/new" className={buttonClass("primary")}>
            + Submit a complaint
          </Link>
        }
      />

      {needsInfo.length > 0 && (
        <div className="mb-6 rounded-lg border border-amber-300 bg-amber-50 p-4">
          <p className="text-sm font-semibold text-amber-900">Action needed: the department needs more information</p>
          <ul className="mt-2 space-y-1 text-sm">
            {needsInfo.map((c) => (
              <li key={c.id}>
                <Link href={`/complaints/${c.id}`} className="text-amber-900 underline">
                  {c.trackingCode} — {c.title}
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard label="Submitted" value={total} href="/citizen/complaints" />
        <StatCard label="Open" value={open} tone="warning" />
        <StatCard label="Closed" value={closed} tone="success" />
        <StatCard label="Awaiting your feedback" value={toRate.length} />
      </div>

      <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
        <Card title="Recently updated" actions={<Link href="/citizen/complaints" className="text-sm text-blue-700 hover:underline">View all</Link>} bodyClassName="p-0">
          <ComplaintTable rows={recent} empty="No complaints yet." />
        </Card>
        <div className="space-y-6">
          <Card title="Latest notifications" actions={<Link href="/notifications" className="text-sm text-blue-700 hover:underline">All</Link>}>
            {notes.length === 0 ? (
              <p className="text-sm text-slate-500">No notifications yet.</p>
            ) : (
              <ul className="space-y-3">
                {notes.map((n) => (
                  <li key={n.id} className="text-sm">
                    <Link href={n.complaintId ? `/complaints/${n.complaintId}` : "/notifications"} className={`font-medium hover:underline ${n.isRead ? "text-slate-700" : "text-blue-800"}`}>
                      {!n.isRead && <span className="mr-1.5 inline-block h-2 w-2 rounded-full bg-blue-600" aria-label="unread" />}
                      {n.title}
                    </Link>
                    <p className="text-xs text-slate-500">{fmtRelative(n.createdAt)}</p>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          {toRate.length > 0 && (
            <Card title="Rate your resolved complaints">
              <ul className="space-y-2 text-sm">
                {toRate.map((c) => (
                  <li key={c.id}>
                    <Link href={`/complaints/${c.id}`} className="text-blue-700 hover:underline">
                      {c.trackingCode} — {c.title}
                    </Link>
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </div>
      </div>
    </>
  );
}
