import type { Metadata } from "next";
import { requireUser } from "@/lib/auth";
import { departmentComparison, parseFilters } from "@/lib/reports";
import { fmtDate, isoDay } from "@/lib/format";
import { Alert, Card, PageHeader, Table, buttonClass, inputClass, td } from "@/components/ui";

export const metadata: Metadata = { title: "Department comparison" };

export default async function DepartmentComparisonPage({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  await requireUser(["MONITOR", "SUPER_ADMIN"]);
  const f = parseFilters(await searchParams);
  const rows = await departmentComparison(f);

  return (
    <>
      <PageHeader title="Department comparison" description={`Complaints submitted ${fmtDate(f.from)} – ${fmtDate(f.to)}.`} />
      <form method="get" className="mb-4 flex flex-wrap items-end gap-3">
        <label>
          <span className="text-xs font-medium text-slate-600">From</span>
          <input type="date" name="from" defaultValue={isoDay(f.from)} className={`${inputClass} mt-1 py-1.5`} />
        </label>
        <label>
          <span className="text-xs font-medium text-slate-600">To</span>
          <input type="date" name="to" defaultValue={isoDay(f.to)} className={`${inputClass} mt-1 py-1.5`} />
        </label>
        <button className={buttonClass("primary", "sm")}>Apply</button>
      </form>
      <div className="mb-4">
        <Alert tone="info">
          Read with context: departments handle different kinds of problems with different difficulty and staffing. Use these figures to ask questions, not to rank departments or staff.
        </Alert>
      </div>
      <Card bodyClassName="p-0">
        <Table head={["Department", "Received", "Open", "Closed", "Overdue now", "Avg. days to close", "Avg. rating", "Field staff", "Received per staff"]}>
          {rows.map((d) => (
            <tr key={d.id} className="hover:bg-slate-50">
              <td className={`${td} font-medium text-slate-900`}>{d.name}</td>
              <td className={`${td} tabular-nums`}>{d.received}</td>
              <td className={`${td} tabular-nums`}>{d.open}</td>
              <td className={`${td} tabular-nums`}>{d.closed}</td>
              <td className={`${td} tabular-nums ${d.overdue ? "font-semibold text-red-700" : ""}`}>{d.overdue}</td>
              <td className={`${td} tabular-nums`}>{d.avgDays == null ? "—" : d.avgDays.toFixed(1)}</td>
              <td className={`${td} tabular-nums`}>{d.avgRating == null ? "—" : `${d.avgRating.toFixed(1)} / 5`}</td>
              <td className={`${td} tabular-nums`}>{d.staff}</td>
              <td className={`${td} tabular-nums`}>{d.perStaff == null ? "—" : d.perStaff.toFixed(1)}</td>
            </tr>
          ))}
        </Table>
        <p className="border-t border-slate-100 px-4 py-3 text-xs text-slate-500">
          Avg. days to close = mean of (closure − submission) for complaints closed among those received in the period. Overdue now = past target date and not closed/rejected.
        </p>
      </Card>
    </>
  );
}
