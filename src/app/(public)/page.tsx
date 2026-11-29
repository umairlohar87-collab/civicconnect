import Link from "next/link";
import { db } from "@/lib/db";
import { buttonClass } from "@/components/ui";
import { fmtDays } from "@/lib/format";

export const dynamic = "force-dynamic";

const STEPS = [
  ["Submit", "Describe the problem, choose a category, mark the location and attach photos."],
  ["Routed", "The complaint goes automatically to the department responsible for that category."],
  ["Assigned", "A department administrator reviews it, sets a priority and assigns a field employee."],
  ["Resolved", "The employee records progress and evidence; the department verifies the work."],
  ["Feedback", "You rate the outcome, or request reopening if the problem is still there."],
];

const FAQ = [
  ["Do I need an account?", "Yes, to submit a complaint and receive updates. Anyone can check the status of a complaint using its tracking reference on the Track page."],
  ["Which department handles my problem?", "You don't need to know. Choose the closest category and CivicConnect routes it to the responsible department automatically."],
  ["What is a tracking reference?", "A unique code such as CC-7KQ2-M9XD that you receive immediately after submitting. Use it to follow progress."],
  ["Is my personal information public?", "No. Public pages only show aggregated statistics. Your name, phone number and complaint details are only visible to you and the staff handling the case."],
  ["What if the problem comes back?", "Within the reopening window after closure you can request reopening with a reason. The full history is preserved."],
  ["Is this an official government service?", "No. CivicConnect is an academic prototype using fictional sample data and has no connection to any government department."],
];

export default async function LandingPage() {
  const [total, closed, categories, closedRows] = await Promise.all([
    db.complaint.count(),
    db.complaint.count({ where: { status: "CLOSED" } }),
    db.category.findMany({
      where: { isActive: true },
      include: { department: { select: { name: true } }, _count: { select: { complaints: true } } },
      orderBy: { name: "asc" },
    }),
    db.complaint.findMany({ where: { status: "CLOSED", closedAt: { not: null } }, select: { createdAt: true, closedAt: true } }),
  ]);
  const avg = closedRows.length
    ? closedRows.reduce((s, r) => s + (r.closedAt!.getTime() - r.createdAt.getTime()), 0) / closedRows.length
    : null;

  return (
    <>
      <section className="bg-[#1b3149] text-white">
        <div className="mx-auto grid max-w-6xl gap-10 px-4 py-16 md:grid-cols-[1.3fr_1fr] md:py-20">
          <div>
            <p className="text-sm font-semibold uppercase tracking-widest text-blue-300">Public service complaints</p>
            <h1 className="mt-3 text-4xl font-bold leading-tight tracking-tight md:text-5xl">
              Report a problem. Track it to resolution.
            </h1>
            <p className="mt-4 max-w-xl text-lg text-slate-200">
              Broken streetlight, water leak, uncollected waste or a damaged road? CivicConnect sends your complaint to the
              responsible department and keeps you updated at every step.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link href="/citizen/complaints/new" className="inline-flex items-center rounded-md bg-white px-5 py-2.5 text-sm font-semibold text-[#1b3149] shadow hover:bg-blue-50">
                Submit a complaint
              </Link>
              <Link href="/track" className="inline-flex items-center rounded-md px-5 py-2.5 text-sm font-semibold text-white ring-1 ring-inset ring-white/40 hover:bg-white/10">
                Track with a reference
              </Link>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3 self-center">
            {[
              ["Complaints received", total.toLocaleString()],
              ["Resolved & closed", closed.toLocaleString()],
              ["Closure rate", total ? `${Math.round((closed / total) * 100)}%` : "—"],
              ["Avg. time to close", avg ? fmtDays(avg) : "—"],
            ].map(([k, v]) => (
              <div key={k} className="rounded-lg bg-white/10 p-4 ring-1 ring-white/15">
                <p className="text-2xl font-bold tabular-nums">{v}</p>
                <p className="mt-1 text-xs text-slate-300">{k}</p>
              </div>
            ))}
            <p className="col-span-2 text-xs text-slate-400">
              Aggregated statistics only (all time, fictional demo data). Closure rate = closed ÷ all complaints received.
              Time to close = submission → verified closure.
            </p>
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-4 py-14">
        <h2 className="text-2xl font-bold text-[#1b3149]">How it works</h2>
        <ol className="mt-6 grid gap-4 md:grid-cols-5">
          {STEPS.map(([t, d], i) => (
            <li key={t} className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
              <span className="flex h-7 w-7 items-center justify-center rounded-full bg-blue-700 text-sm font-bold text-white">{i + 1}</span>
              <p className="mt-3 font-semibold text-slate-900">{t}</p>
              <p className="mt-1 text-sm text-slate-600">{d}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="border-y border-slate-200 bg-slate-50">
        <div className="mx-auto max-w-6xl px-4 py-14">
          <h2 className="text-2xl font-bold text-[#1b3149]">Service categories</h2>
          <p className="mt-1 text-sm text-slate-600">Each category is routed to one responsible department.</p>
          <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {categories.map((c) => (
              <div key={c.id} className="rounded-lg border border-slate-200 bg-white p-4">
                <p className="font-semibold text-slate-900">{c.name}</p>
                <p className="mt-1 text-sm text-slate-600">{c.description}</p>
                <p className="mt-3 text-xs text-slate-500">
                  {c.department.name} · target {c.slaDays} day{c.slaDays === 1 ? "" : "s"} · {c._count.complaints} reports
                </p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section id="faq" className="mx-auto max-w-4xl px-4 py-14">
        <h2 className="text-2xl font-bold text-[#1b3149]">Help & FAQ</h2>
        <div className="mt-6 divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
          {FAQ.map(([q, a]) => (
            <details key={q} className="group p-4">
              <summary className="cursor-pointer list-none font-medium text-slate-900 marker:hidden">
                <span className="mr-2 inline-block text-blue-700 transition group-open:rotate-90">›</span>
                {q}
              </summary>
              <p className="mt-2 pl-5 text-sm text-slate-600">{a}</p>
            </details>
          ))}
        </div>
        <div className="mt-8 text-center">
          <Link href="/register" className={buttonClass("primary")}>
            Create a citizen account
          </Link>
        </div>
      </section>
    </>
  );
}
