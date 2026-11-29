import Link from "next/link";
import { Suspense } from "react";
import { redirect } from "next/navigation";
import { getCurrentUser } from "@/lib/auth";
import { db } from "@/lib/db";
import { ROLE_LABELS } from "@/lib/constants";
import { logoutAction } from "@/app/actions/auth";
import { Logo, PrototypeNotice } from "@/components/brand";
import { SideNav } from "@/components/nav";

export const dynamic = "force-dynamic";

// Shell for every signed-in area. Each page ALSO calls requireUser(roles)
// because layouts are not a sufficient authorization boundary.
export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const user = await getCurrentUser();
  if (!user) redirect("/login");
  const unread = await db.notification.count({ where: { userId: user.id, isRead: false } });

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[250px_1fr]">
      <aside className="bg-[#1b3149] px-3 py-4 lg:sticky lg:top-0 lg:h-screen lg:overflow-y-auto">
        <div className="mb-5 px-2">
          <Logo href="/dashboard" light />
        </div>
        <Suspense>
          <SideNav role={user.role} unread={unread} />
        </Suspense>
      </aside>
      <div className="flex min-w-0 flex-col">
        <header className="flex items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 py-3 sm:px-6">
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold text-slate-900">{user.fullName}</p>
            <p className="truncate text-xs text-slate-500">
              {ROLE_LABELS[user.role]}
              {user.departmentName ? ` · ${user.departmentName}` : ""}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Link
              href="/notifications"
              className="relative rounded-md p-2 text-slate-600 hover:bg-slate-100"
              aria-label={`Notifications (${unread} unread)`}
            >
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden>
                <path d="M18 8a6 6 0 1 0-12 0c0 7-3 9-3 9h18s-3-2-3-9M13.7 21a2 2 0 0 1-3.4 0" />
              </svg>
              {unread > 0 && (
                <span className="absolute -right-0.5 -top-0.5 min-w-[18px] rounded-full bg-red-600 px-1 text-center text-[10px] font-bold leading-[18px] text-white">
                  {unread > 99 ? "99+" : unread}
                </span>
              )}
            </Link>
            <form action={logoutAction}>
              <button className="rounded-md px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100">Sign out</button>
            </form>
          </div>
        </header>
        <main className="flex-1 px-4 py-6 sm:px-6 lg:px-8">{children}</main>
        <footer className="border-t border-slate-200 px-6 py-3">
          <PrototypeNotice />
        </footer>
      </div>
    </div>
  );
}
