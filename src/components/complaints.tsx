import Link from "next/link";
import type { ReactNode } from "react";
import { EmptyState, OverdueBadge, PriorityBadge, StatusBadge, Table, td, inputClass, buttonClass } from "./ui";
import { fmtDate, fmtDateTime, fmtRelative } from "@/lib/format";
import { isOverdue } from "@/lib/sla";
import { AREA_NAMES, PRIORITIES, PRIORITY_LABELS, STATUSES, STATUS_SHORT, type Status } from "@/lib/constants";

export type ComplaintRow = {
  id: string;
  trackingCode: string;
  title: string;
  status: string;
  priority: string;
  area: string;
  createdAt: Date;
  dueAt: Date | null;
  category: { name: string };
  department?: { name: string };
  assignee?: string | null;
};

export function ComplaintTable({
  rows,
  showDepartment = false,
  showAssignee = false,
  empty = "No complaints found.",
}: {
  rows: ComplaintRow[];
  showDepartment?: boolean;
  showAssignee?: boolean;
  empty?: ReactNode;
}) {
  if (rows.length === 0) return <EmptyState title={typeof empty === "string" ? empty : "Nothing here"}>{typeof empty === "string" ? null : empty}</EmptyState>;
  const now = new Date();
  const head = ["Reference", "Complaint", "Status", "Priority", ...(showDepartment ? ["Department"] : []), ...(showAssignee ? ["Assignee"] : []), "Submitted", "Target date"];
  return (
    <Table head={head}>
      {rows.map((c) => {
        const overdue = isOverdue(c, now);
        return (
          <tr key={c.id} className={overdue ? "bg-red-50/40 hover:bg-red-50" : "hover:bg-slate-50"}>
            <td className={td}>
              <Link href={`/complaints/${c.id}`} className="font-mono text-xs font-semibold text-blue-700 hover:underline">
                {c.trackingCode}
              </Link>
            </td>
            <td className="max-w-xs px-3 py-2.5">
              <Link href={`/complaints/${c.id}`} className="line-clamp-1 font-medium text-slate-900 hover:underline">
                {c.title}
              </Link>
              <p className="text-xs text-slate-500">
                {c.category.name} · {c.area}
              </p>
            </td>
            <td className={td}>
              <div className="flex items-center gap-1">
                <StatusBadge status={c.status} />
                {overdue && <OverdueBadge />}
              </div>
            </td>
            <td className={td}>
              <PriorityBadge priority={c.priority} />
            </td>
            {showDepartment && <td className={td}>{c.department?.name}</td>}
            {showAssignee && <td className={td}>{c.assignee ?? <span className="text-slate-400">Unassigned</span>}</td>}
            <td className={td} title={fmtDateTime(c.createdAt)}>
              {fmtRelative(c.createdAt, now)}
            </td>
            <td className={`${td} ${overdue ? "font-semibold text-red-700" : ""}`}>{fmtDate(c.dueAt)}</td>
          </tr>
        );
      })}
    </Table>
  );
}

export function ComplaintFilters({
  values,
  categories,
  departments,
  employees,
  views,
}: {
  values: Record<string, string | undefined>;
  categories: { id: string; name: string }[];
  departments?: { id: string; name: string }[];
  employees?: { id: string; name: string }[];
  views?: { value: string; label: string }[];
}) {
  const sel = (name: string, label: string, options: { value: string; label: string }[]) => (
    <label className="block min-w-[9rem] flex-1">
      <span className="text-xs font-medium text-slate-600">{label}</span>
      <select name={name} defaultValue={values[name] ?? ""} className={`${inputClass} mt-1 py-1.5`}>
        <option value="">All</option>
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  );
  return (
    <form method="get" className="mb-4 flex flex-wrap items-end gap-3 rounded-lg border border-slate-200 bg-white p-3 shadow-sm">
      <label className="block min-w-[12rem] flex-[2]">
        <span className="text-xs font-medium text-slate-600">Search</span>
        <input name="q" defaultValue={values.q ?? ""} placeholder="Reference, title or address" className={`${inputClass} mt-1 py-1.5`} />
      </label>
      {views && sel("view", "View", views)}
      {sel("status", "Status", STATUSES.map((s) => ({ value: s, label: STATUS_SHORT[s] })))}
      {sel("priority", "Priority", PRIORITIES.map((p) => ({ value: p, label: PRIORITY_LABELS[p] })))}
      {sel("categoryId", "Category", categories.map((c) => ({ value: c.id, label: c.name })))}
      {departments && sel("departmentId", "Department", departments.map((d) => ({ value: d.id, label: d.name })))}
      {employees && sel("employeeId", "Assignee", employees.map((e) => ({ value: e.id, label: e.name })))}
      {sel("area", "Area", AREA_NAMES.map((a) => ({ value: a, label: a })))}
      <div className="flex gap-2">
        <button className={buttonClass("primary", "sm")}>Apply</button>
        <Link href="?" className={buttonClass("secondary", "sm")}>
          Reset
        </Link>
      </div>
    </form>
  );
}

export type TimelineEvent = {
  id: string;
  at: Date;
  kind: "status" | "work" | "assignment" | "feedback" | "escalation";
  title: string;
  actor?: string | null;
  body?: string | null;
  status?: string;
  attachment?: { id: string; name: string } | null;
};

const DOT: Record<TimelineEvent["kind"], string> = {
  status: "bg-blue-600",
  work: "bg-violet-600",
  assignment: "bg-indigo-500",
  feedback: "bg-emerald-600",
  escalation: "bg-red-600",
};

export function Timeline({ events }: { events: TimelineEvent[] }) {
  if (events.length === 0) return <p className="text-sm text-slate-500">No history yet.</p>;
  return (
    <ol className="relative space-y-5 border-l-2 border-slate-200 pl-6">
      {events.map((e) => (
        <li key={e.id} className="relative">
          <span className={`absolute -left-[31px] top-1 h-3.5 w-3.5 rounded-full ring-4 ring-white ${DOT[e.kind]}`} aria-hidden />
          <div className="flex flex-wrap items-center gap-2">
            {e.status ? <StatusBadge status={e.status} /> : <span className="text-sm font-semibold text-slate-900">{e.title}</span>}
            <span className="text-xs text-slate-500">{fmtDateTime(e.at)}</span>
          </div>
          {e.actor && <p className="mt-0.5 text-xs text-slate-500">by {e.actor}</p>}
          {e.body && <p className="mt-1 whitespace-pre-line text-sm text-slate-700">{e.body}</p>}
          {e.attachment && (
            <a href={`/api/files/${e.attachment.id}`} target="_blank" rel="noreferrer" className="mt-2 block w-fit">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={`/api/files/${e.attachment.id}`} alt={e.attachment.name} className="h-24 w-32 rounded-md object-cover ring-1 ring-slate-200" />
            </a>
          )}
        </li>
      ))}
    </ol>
  );
}

export function statusLabel(s: string) {
  return STATUS_SHORT[s as Status] ?? s;
}
