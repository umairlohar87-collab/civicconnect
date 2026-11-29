import type { Metadata } from "next";
import { db } from "@/lib/db";
import { normalizeTrackingCode } from "@/lib/tracking";
import { fmtDate, fmtDateTime } from "@/lib/format";
import { buttonClass, inputClass, StatusBadge } from "@/components/ui";
import { STATUS_SHORT, type Status } from "@/lib/constants";

export const metadata: Metadata = { title: "Track a complaint" };

/**
 * Public status lookup by tracking reference. Shows ONLY non-personal
 * information: category, area, status timeline (no names, descriptions,
 * exact addresses, photos or staff notes).
 */
export default async function TrackPage({ searchParams }: { searchParams: Promise<{ code?: string }> }) {
  const { code } = await searchParams;
  const normalized = code ? normalizeTrackingCode(code) : "";
  const complaint = normalized
    ? await db.complaint.findUnique({
        where: { trackingCode: normalized },
        select: {
          trackingCode: true,
          status: true,
          area: true,
          createdAt: true,
          dueAt: true,
          category: { select: { name: true } },
          department: { select: { name: true } },
          history: { select: { newStatus: true, changedAt: true }, orderBy: { changedAt: "asc" } },
        },
      })
    : null;

  return (
    <div className="mx-auto max-w-2xl px-4 py-12">
      <h1 className="text-2xl font-bold text-[#1b3149]">Track a complaint</h1>
      <p className="mt-1 text-sm text-slate-600">Enter the tracking reference you received after submitting, e.g. CC-7KQ2-M9XD.</p>
      <form className="mt-6 flex gap-2" action="/track">
        <label htmlFor="code" className="sr-only">
          Tracking reference
        </label>
        <input id="code" name="code" defaultValue={code ?? ""} placeholder="CC-XXXX-XXXX" className={`${inputClass} font-mono uppercase`} required />
        <button className={buttonClass("primary")}>Track</button>
      </form>

      {normalized && !complaint && (
        <p className="mt-6 rounded-md border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          No complaint found with reference <span className="font-mono">{normalized}</span>. Check the code and try again.
        </p>
      )}

      {complaint && (
        <div className="mt-8 rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="font-mono text-lg font-semibold">{complaint.trackingCode}</p>
            <StatusBadge status={complaint.status} />
          </div>
          <dl className="mt-4 grid grid-cols-2 gap-3 text-sm">
            <div>
              <dt className="text-slate-500">Category</dt>
              <dd className="font-medium">{complaint.category.name}</dd>
            </div>
            <div>
              <dt className="text-slate-500">Department</dt>
              <dd className="font-medium">{complaint.department.name}</dd>
            </div>
            <div>
              <dt className="text-slate-500">Area</dt>
              <dd className="font-medium">{complaint.area}</dd>
            </div>
            <div>
              <dt className="text-slate-500">Submitted</dt>
              <dd className="font-medium">{fmtDate(complaint.createdAt)}</dd>
            </div>
          </dl>
          <h2 className="mt-6 text-sm font-semibold text-slate-900">Status history</h2>
          <ol className="mt-3 space-y-2 border-l-2 border-slate-200 pl-4">
            {complaint.history.map((h, i) => (
              <li key={i} className="text-sm">
                <span className="font-medium">{STATUS_SHORT[h.newStatus as Status] ?? h.newStatus}</span>
                <span className="text-slate-500"> · {fmtDateTime(h.changedAt)}</span>
              </li>
            ))}
          </ol>
          <p className="mt-6 text-xs text-slate-500">
            For privacy, only the status is shown here. Sign in to see full details, notes and photos.
          </p>
        </div>
      )}
    </div>
  );
}
