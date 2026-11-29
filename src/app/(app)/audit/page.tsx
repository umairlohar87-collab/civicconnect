import type { Metadata } from "next";
import Link from "next/link";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { fmtDateTime } from "@/lib/format";
import { Card, PageHeader, Table, buttonClass, inputClass, td } from "@/components/ui";
import { ROLE_LABELS, type Role } from "@/lib/constants";

export const metadata: Metadata = { title: "Audit trail" };
const PAGE = 50;

export default async function AuditPage({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  await requireUser(["SUPER_ADMIN", "MONITOR"]);
  const sp = await searchParams;
  const page = Math.max(1, Number(sp.page) || 1);
  const where = {
    ...(sp.action ? { action: sp.action } : {}),
    ...(sp.entityType ? { entityType: sp.entityType } : {}),
    ...(sp.entityId ? { entityId: sp.entityId } : {}),
  };
  const [rows, total, actions, types] = await Promise.all([
    db.auditLog.findMany({
      where,
      include: { actor: { select: { fullName: true, role: true } } },
      orderBy: { createdAt: "desc" },
      skip: (page - 1) * PAGE,
      take: PAGE,
    }),
    db.auditLog.count({ where }),
    db.auditLog.findMany({ distinct: ["action"], select: { action: true }, orderBy: { action: "asc" } }),
    db.auditLog.findMany({ distinct: ["entityType"], select: { entityType: true }, orderBy: { entityType: "asc" } }),
  ]);
  const pages = Math.max(1, Math.ceil(total / PAGE));
  const qs = (p: number) => `?${new URLSearchParams({ ...(sp.action ? { action: sp.action } : {}), ...(sp.entityType ? { entityType: sp.entityType } : {}), page: String(p) })}`;

  return (
    <>
      <PageHeader title="Audit trail" description="Security-relevant and workflow actions: who did what, to which record, and when. Passwords and tokens are never logged." />
      <form method="get" className="mb-4 flex flex-wrap items-end gap-3">
        <label>
          <span className="text-xs font-medium text-slate-600">Action</span>
          <select name="action" defaultValue={sp.action ?? ""} className={`${inputClass} mt-1 py-1.5`}>
            <option value="">All actions</option>
            {actions.map((a) => (
              <option key={a.action}>{a.action}</option>
            ))}
          </select>
        </label>
        <label>
          <span className="text-xs font-medium text-slate-600">Record type</span>
          <select name="entityType" defaultValue={sp.entityType ?? ""} className={`${inputClass} mt-1 py-1.5`}>
            <option value="">All types</option>
            {types.map((t) => (
              <option key={t.entityType}>{t.entityType}</option>
            ))}
          </select>
        </label>
        <button className={buttonClass("primary", "sm")}>Filter</button>
        <Link href="/audit" className={buttonClass("secondary", "sm")}>
          Reset
        </Link>
      </form>
      <Card bodyClassName="p-0">
        <Table head={["Time", "Actor", "Action", "Record", "Details"]}>
          {rows.map((l) => (
            <tr key={l.id} className="align-top hover:bg-slate-50">
              <td className={td}>{fmtDateTime(l.createdAt)}</td>
              <td className={td}>
                {l.actor ? (
                  <>
                    {l.actor.fullName}
                    <span className="block text-xs text-slate-500">{ROLE_LABELS[l.actor.role as Role]}</span>
                  </>
                ) : (
                  <span className="text-slate-500">System</span>
                )}
              </td>
              <td className={`${td} font-mono text-xs`}>{l.action}</td>
              <td className={td}>
                {l.entityType === "Complaint" && l.entityId ? (
                  <Link href={`/complaints/${l.entityId}`} className="text-blue-700 hover:underline">
                    Complaint
                  </Link>
                ) : (
                  l.entityType
                )}
              </td>
              <td className="max-w-md break-all px-3 py-2.5 font-mono text-xs text-slate-600">{l.details}</td>
            </tr>
          ))}
        </Table>
      </Card>
      <div className="mt-4 flex items-center justify-between text-sm text-slate-600">
        <p>
          {total} entries · page {page} of {pages}
        </p>
        <div className="flex gap-2">
          {page > 1 && (
            <Link href={qs(page - 1)} className={buttonClass("secondary", "sm")}>
              ← Newer
            </Link>
          )}
          {page < pages && (
            <Link href={qs(page + 1)} className={buttonClass("secondary", "sm")}>
              Older →
            </Link>
          )}
        </div>
      </div>
    </>
  );
}
