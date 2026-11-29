import type { Metadata } from "next";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { Card, EmptyState, PageHeader, buttonClass } from "@/components/ui";
import { markAllReadAction, openNotificationAction } from "@/app/actions/notifications";
import { fmtDateTime, fmtRelative } from "@/lib/format";

export const metadata: Metadata = { title: "Notifications" };

export default async function NotificationsPage() {
  const user = await requireUser();
  const items = await db.notification.findMany({ where: { userId: user.id }, orderBy: { createdAt: "desc" }, take: 100 });
  const unread = items.filter((n) => !n.isRead).length;

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        title="Notifications"
        description={`${unread} unread`}
        actions={
          unread > 0 && (
            <form action={markAllReadAction}>
              <button className={buttonClass("secondary", "sm")}>Mark all as read</button>
            </form>
          )
        }
      />
      {items.length === 0 ? (
        <EmptyState title="No notifications yet">You&apos;ll be notified about submissions, assignments, status changes and deadlines.</EmptyState>
      ) : (
        <Card bodyClassName="p-0">
          <ul className="divide-y divide-slate-100">
            {items.map((n) => (
              <li key={n.id}>
                <form action={openNotificationAction}>
                  <input type="hidden" name="id" value={n.id} />
                  <button className={`flex w-full items-start gap-3 px-5 py-3.5 text-left hover:bg-slate-50 ${n.isRead ? "" : "bg-blue-50/50"}`}>
                    <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${n.isRead ? "bg-transparent" : "bg-blue-600"}`} aria-label={n.isRead ? undefined : "Unread"} />
                    <span className="min-w-0 flex-1">
                      <span className={`block text-sm ${n.isRead ? "text-slate-800" : "font-semibold text-slate-900"}`}>{n.title}</span>
                      <span className="block text-sm text-slate-600">{n.message}</span>
                    </span>
                    <span className="shrink-0 text-xs text-slate-500" title={fmtDateTime(n.createdAt)}>
                      {fmtRelative(n.createdAt)}
                    </span>
                  </button>
                </form>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}
