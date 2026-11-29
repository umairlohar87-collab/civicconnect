import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { canManageDepartment, canViewComplaint } from "@/lib/rbac";
import { computeDueDate, isOverdue, isWithinDays } from "@/lib/sla";
import { getNumberSetting } from "@/lib/settings";
import { fmtDate, fmtDateTime } from "@/lib/format";
import { Alert, Card, DefinitionList, OverdueBadge, PriorityBadge, StatusBadge } from "@/components/ui";
import { Timeline, type TimelineEvent } from "@/components/complaints";
import { SinglePointMap } from "@/components/map";
import { ROLE_LABELS, FINAL_STATUSES, type Priority, type Role, type Status } from "@/lib/constants";
import { AdminPanels, CitizenPanels, EmployeePanels, FollowUpPanel, ResolveEscalationButton } from "./panels";

export const metadata: Metadata = { title: "Complaint" };

export default async function ComplaintPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ created?: string }>;
}) {
  const user = await requireUser();
  const { id } = await params;
  const { created } = await searchParams;

  const c = await db.complaint.findUnique({
    where: { id },
    include: {
      citizen: { select: { fullName: true, phone: true, email: true } },
      category: true,
      department: true,
      attachments: { orderBy: { createdAt: "asc" } },
      assignments: {
        orderBy: { assignedAt: "asc" },
        include: { employee: { include: { user: { select: { fullName: true } } } }, assignedBy: { select: { fullName: true } } },
      },
      history: { orderBy: { changedAt: "asc" }, include: { changedBy: { select: { fullName: true, role: true } } } },
      workUpdates: { orderBy: { createdAt: "asc" }, include: { employee: { include: { user: { select: { fullName: true } } } }, attachment: true } },
      feedback: { orderBy: { createdAt: "asc" } },
      escalations: { orderBy: { escalatedAt: "asc" }, include: { escalatedTo: { select: { fullName: true } } } },
    },
  });
  // Not-found and not-permitted look identical, so record existence isn't leaked.
  if (!c || !canViewComplaint(user, c)) notFound();

  const isCitizen = user.role === "CITIZEN";
  const isStaff = !isCitizen;
  const canManage = canManageDepartment(user, c.departmentId);
  const current = c.assignments.find((a) => !a.unassignedAt) ?? null;
  const isAssignee = user.role === "EMPLOYEE" && current?.employeeId === user.employeeId;
  const overdue = isOverdue(c);
  const final = FINAL_STATUSES.includes(c.status as Status);

  const duplicate = isStaff && c.possibleDuplicateOfId
    ? await db.complaint.findUnique({ where: { id: c.possibleDuplicateOfId }, select: { id: true, trackingCode: true, title: true, status: true } })
    : null;

  // Actor names are shown to staff; citizens see role labels only (staff privacy).
  const actorName = (u: { fullName: string; role: string } | null) =>
    !u ? "System" : isStaff ? `${u.fullName} (${ROLE_LABELS[u.role as Role]})` : u.role === "CITIZEN" ? "You" : ROLE_LABELS[u.role as Role];

  // Citizens see reasons meant for them (rejection, info requests, resolution
  // notes, their own messages) but not internal staff notes such as
  // assignment instructions (which name employees), task flags or returns.
  const citizenReason = (h: { newStatus: string; reason: string | null; changedBy: { role: string } | null }) => {
    if (!h.reason) return null;
    if (h.changedBy?.role === "CITIZEN") return h.reason;
    if (h.newStatus === "ASSIGNED") return "A field employee has been assigned.";
    if (h.newStatus === "UNDER_REVIEW" && h.changedBy?.role === "EMPLOYEE") return "Returned to the department for review.";
    if (h.newStatus === "IN_PROGRESS" && h.reason.startsWith("Returned")) return "Further work is being carried out.";
    return h.reason;
  };

  const events: TimelineEvent[] = [
    ...c.history.map((h) => ({
      id: `h-${h.id}`,
      at: h.changedAt,
      kind: "status" as const,
      title: h.newStatus,
      status: h.newStatus,
      actor: actorName(h.changedBy),
      body: isStaff ? h.reason : citizenReason(h),
    })),
    ...c.workUpdates
      .filter((w) => !w.isResolution) // resolution notes are already in the status history
      .map((w) => ({
        id: `w-${w.id}`,
        at: w.createdAt,
        kind: "work" as const,
        title: "Progress update",
        actor: isStaff ? w.employee.user.fullName : "Field employee",
        body: w.progressNote,
        attachment: w.attachment ? { id: w.attachment.id, name: w.attachment.originalName } : null,
      })),
    ...c.workUpdates
      .filter((w) => w.isResolution && w.attachment)
      .map((w) => ({
        id: `r-${w.id}`,
        at: w.createdAt,
        kind: "work" as const,
        title: "Resolution evidence",
        actor: isStaff ? w.employee.user.fullName : "Field employee",
        attachment: { id: w.attachment!.id, name: w.attachment!.originalName },
      })),
    ...c.feedback.map((f) => ({
      id: `f-${f.id}`,
      at: f.createdAt,
      kind: "feedback" as const,
      title: `Citizen feedback: ${"★".repeat(f.rating)}${"☆".repeat(5 - f.rating)}`,
      body: f.comment,
    })),
    ...(isStaff
      ? c.escalations.map((e) => ({
          id: `e-${e.id}`,
          at: e.escalatedAt,
          kind: "escalation" as const,
          title: `Escalated to ${e.escalatedTo.fullName}${e.resolvedAt ? " (handled)" : ""}`,
          body: e.reason,
        }))
      : []),
  ].sort((a, b) => a.at.getTime() - b.at.getTime());

  // Data for action panels
  let adminData: { employees: { id: string; name: string; jobTitle: string; active: number }[] } | null = null;
  if (canManage && !final) {
    const emps = await db.employee.findMany({
      where: { departmentId: c.departmentId, isActive: true, user: { role: "EMPLOYEE", isActive: true } },
      include: {
        user: { select: { fullName: true } },
        _count: { select: { assignments: { where: { unassignedAt: null, complaint: { status: { in: ["ASSIGNED", "IN_PROGRESS", "RESOLVED"] } } } } } },
      },
      orderBy: { user: { fullName: "asc" } },
    });
    adminData = { employees: emps.map((e) => ({ id: e.id, name: e.user.fullName, jobTitle: e.jobTitle, active: e._count.assignments })) };
  }

  let citizenData: { canGiveFeedback: boolean; canReopen: boolean; reopenWindowDays: number } | null = null;
  if (isCitizen) {
    const windowDays = await getNumberSetting("reopenWindowDays");
    const closedRecently = c.status === "CLOSED" && isWithinDays(c.closedAt, windowDays);
    citizenData = {
      canGiveFeedback: c.status === "CLOSED" && !c.feedback.some((f) => f.cycle === c.reopenCount),
      canReopen: closedRecently,
      reopenWindowDays: windowDays,
    };
  }

  const photos = c.attachments.filter((a) => a.kind === "COMPLAINT_PHOTO");
  const openEscalations = c.escalations.filter((e) => !e.resolvedAt);

  return (
    <div className="mx-auto max-w-6xl">
      {created && (
        <div className="mb-5">
          <Alert tone="success">
            <p className="font-semibold">Your complaint was submitted.</p>
            <p className="mt-1">
              Tracking reference: <span className="font-mono text-base font-bold">{c.trackingCode}</span> — keep it to follow progress. It was routed to{" "}
              <strong>{c.department.name}</strong>.
            </p>
          </Alert>
        </div>
      )}

      <div className="mb-6">
        <Link href={isCitizen ? "/citizen/complaints" : user.role === "EMPLOYEE" ? "/employee" : "/complaints"} className="text-sm text-blue-700 hover:underline">
          ← Back
        </Link>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <span className="font-mono text-sm font-semibold text-slate-500">{c.trackingCode}</span>
          <StatusBadge status={c.status} />
          <PriorityBadge priority={c.priority} />
          {overdue && <OverdueBadge />}
          {c.reopenCount > 0 && <span className="text-xs text-orange-700">Reopened {c.reopenCount}×</span>}
        </div>
        <h1 className="mt-1 text-2xl font-bold text-[#1b3149]">{c.title}</h1>
      </div>

      <div className="grid gap-6 lg:grid-cols-[1fr_360px]">
        <div className="min-w-0 space-y-6">
          {c.status === "REJECTED" && c.rejectionReason && (
            <Alert tone="error">
              <strong>Rejected:</strong> {c.rejectionReason}
            </Alert>
          )}
          {isStaff && c.status === "NEEDS_INFO" && c.infoRequest && (
            <Alert tone="warning">
              <strong>Waiting for citizen:</strong> {c.infoRequest}
            </Alert>
          )}
          {duplicate && (
            <Alert tone="warning">
              <strong>Possible duplicate</strong> of{" "}
              <Link href={`/complaints/${duplicate.id}`} className="font-mono underline">
                {duplicate.trackingCode}
              </Link>{" "}
              (“{duplicate.title}”). Flagged automatically by category, location and time — please review; nothing was merged.
            </Alert>
          )}
          {isStaff && openEscalations.length > 0 && (
            <Alert tone="error">
              <div className="space-y-2">
                {openEscalations.map((e) => (
                  <div key={e.id} className="flex flex-wrap items-center justify-between gap-2">
                    <span>
                      <strong>Escalated</strong> {fmtDate(e.escalatedAt)}: {e.reason}
                    </span>
                    {(user.role !== "EMPLOYEE") && <ResolveEscalationButton escalationId={e.id} />}
                  </div>
                ))}
              </div>
            </Alert>
          )}

          <Card title="Complaint details">
            <p className="whitespace-pre-line text-sm text-slate-800">{c.description}</p>
            <div className="mt-5 border-t border-slate-100 pt-5">
              <DefinitionList
                items={[
                  ["Category", c.category.name],
                  ["Responsible department", c.department.name],
                  ["Area", c.area],
                  ["Location", c.addressText],
                  ["Submitted", fmtDateTime(c.createdAt)],
                  ["Target date", <span key="due" className={overdue ? "font-semibold text-red-700" : ""}>{fmtDate(c.dueAt)}</span>],
                  ...(c.resolvedAt ? ([["Work completed", fmtDateTime(c.resolvedAt)]] as [string, string][]) : []),
                  ...(c.closedAt ? ([["Closed", fmtDateTime(c.closedAt)]] as [string, string][]) : []),
                  ...(isStaff ? ([["Submitted by", c.citizen.fullName]] as [string, string][]) : []),
                  // Contact details only for the staff who act on the case (not monitoring).
                  ...(isStaff && user.role !== "MONITOR"
                    ? ([["Citizen contact", [c.citizen.phone, c.citizen.email].filter(Boolean).join(" · ")]] as [string, string][])
                    : []),
                  ...(isStaff && current ? ([["Assigned to", current.employee.user.fullName]] as [string, string][]) : []),
                ]}
              />
            </div>
            {c.latitude != null && c.longitude != null && (
              <div className="mt-5">
                <SinglePointMap lat={c.latitude} lng={c.longitude} />
              </div>
            )}
          </Card>

          {photos.length > 0 && (
            <Card title={`Photos (${photos.length})`}>
              <div className="flex flex-wrap gap-3">
                {photos.map((p) => (
                  <a key={p.id} href={`/api/files/${p.id}`} target="_blank" rel="noreferrer">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img src={`/api/files/${p.id}`} alt={p.originalName} className="h-32 w-44 rounded-md object-cover ring-1 ring-slate-200 hover:opacity-90" />
                  </a>
                ))}
              </div>
            </Card>
          )}

          <Card title="History" description="Every status change is recorded with actor, time and reason.">
            <Timeline events={events} />
          </Card>

          {isStaff && c.assignments.length > 0 && (
            <Card title="Assignment history">
              <ul className="space-y-2 text-sm">
                {c.assignments.map((a) => (
                  <li key={a.id} className="flex flex-wrap justify-between gap-2 rounded-md bg-slate-50 px-3 py-2">
                    <span>
                      <strong>{a.employee.user.fullName}</strong> · assigned by {a.assignedBy.fullName}
                      {a.notes && <span className="text-slate-600"> — {a.notes}</span>}
                    </span>
                    <span className="text-xs text-slate-500">
                      {fmtDateTime(a.assignedAt)} → {a.unassignedAt ? fmtDateTime(a.unassignedAt) : <strong className="text-emerald-700">current</strong>}
                    </span>
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </div>

        <aside className="space-y-4">
          {canManage && adminData && (
            <AdminPanels
              c={{ id: c.id, status: c.status, priority: c.priority, dueAt: c.dueAt, currentEmployeeId: current?.employeeId ?? null }}
              employees={adminData.employees}
              suggestedDue={computeDueDate(c.category.slaDays, c.priority as Priority)}
            />
          )}
          {isAssignee && (
            <EmployeePanels c={{ id: c.id, status: c.status, requiresEvidence: c.category.requiresEvidence, categoryName: c.category.name }} />
          )}
          {isCitizen && citizenData && <CitizenPanels c={c} {...citizenData} />}
          {(user.role === "MONITOR" || user.role === "SUPER_ADMIN") && !final && <FollowUpPanel complaintId={c.id} />}

          {c.status === "CLOSED" && isCitizen && !citizenData?.canGiveFeedback && !citizenData?.canReopen && (
            <Card>
              <p className="text-sm text-slate-600">This complaint is closed. Closed records are read-only.</p>
            </Card>
          )}
          {final && isStaff && (
            <Card>
              <p className="text-sm text-slate-600">
                This complaint is {c.status === "CLOSED" ? "closed" : "rejected"}. Closed records are read-only; corrections require an authorised action and are audit-logged.
              </p>
            </Card>
          )}
          {user.role === "MONITOR" && (
            <p className="px-1 text-xs text-slate-500">Monitoring officers have read access; they can flag cases but not change status.</p>
          )}
        </aside>
      </div>
    </div>
  );
}
