import { db } from "@/lib/db";
import { getCurrentUser } from "@/lib/auth";
import { parseFilters, reportWhere } from "@/lib/reports";
import { audit } from "@/lib/audit";
import { isOverdue } from "@/lib/sla";
import { isoDay } from "@/lib/format";

// CSV export of complaints for the selected filters. Contains no citizen
// personal data (names, phones, emails).
export async function GET(req: Request) {
  const user = await getCurrentUser();
  if (!user) return new Response("Unauthorized", { status: 401 });
  if (!["SUPER_ADMIN", "DEPT_ADMIN", "MONITOR"].includes(user.role)) return new Response("Forbidden", { status: 403 });

  const sp = Object.fromEntries(new URL(req.url).searchParams);
  const f = parseFilters(sp);
  const rows = await db.complaint.findMany({
    where: reportWhere(user, f),
    orderBy: { createdAt: "asc" },
    include: {
      category: { select: { name: true } },
      department: { select: { name: true } },
      feedback: { select: { rating: true }, orderBy: { createdAt: "desc" }, take: 1 },
    },
  });

  const now = new Date();
  const esc = (v: unknown) => {
    const s = v == null ? "" : String(v);
    // Quote, and neutralise spreadsheet formula injection.
    const safe = /^[=+\-@]/.test(s) ? `'${s}` : s;
    return `"${safe.replace(/"/g, '""')}"`;
  };
  const header = ["tracking_code", "title", "category", "department", "area", "status", "priority", "created_at", "due_at", "resolved_at", "closed_at", "overdue", "days_to_close", "reopen_count", "latest_rating"];
  const lines = rows.map((r) =>
    [
      r.trackingCode,
      r.title,
      r.category.name,
      r.department.name,
      r.area,
      r.status,
      r.priority,
      r.createdAt.toISOString(),
      r.dueAt?.toISOString() ?? "",
      r.resolvedAt?.toISOString() ?? "",
      r.closedAt?.toISOString() ?? "",
      isOverdue(r, now) ? "yes" : "no",
      r.closedAt ? ((r.closedAt.getTime() - r.createdAt.getTime()) / 86400000).toFixed(2) : "",
      r.reopenCount,
      r.feedback[0]?.rating ?? "",
    ]
      .map(esc)
      .join(","),
  );

  await audit(user.id, "REPORT_EXPORTED", "Complaint", null, { rows: rows.length, from: isoDay(f.from), to: isoDay(f.to) });

  return new Response([header.join(","), ...lines].join("\r\n"), {
    headers: {
      "Content-Type": "text/csv; charset=utf-8",
      "Content-Disposition": `attachment; filename="civicconnect-complaints-${isoDay(f.from)}-to-${isoDay(f.to)}.csv"`,
      "Cache-Control": "no-store",
    },
  });
}
