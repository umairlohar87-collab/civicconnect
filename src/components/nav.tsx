"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { useState } from "react";
import type { Role } from "@/lib/constants";

type Item = { href: string; label: string };
type Section = { title?: string; items: Item[] };

export const NAV: Record<Role, Section[]> = {
  CITIZEN: [
    {
      items: [
        { href: "/citizen", label: "Dashboard" },
        { href: "/citizen/complaints/new", label: "Submit complaint" },
        { href: "/citizen/complaints", label: "My complaints" },
      ],
    },
  ],
  DEPT_ADMIN: [
    {
      items: [
        { href: "/department", label: "Department dashboard" },
        { href: "/complaints?view=queue", label: "Review queue" },
        { href: "/complaints?status=RESOLVED", label: "Awaiting verification" },
        { href: "/complaints?view=overdue", label: "Overdue / SLA" },
        { href: "/complaints", label: "All department complaints" },
      ],
    },
    { title: "Management", items: [{ href: "/department/employees", label: "Employees" }, { href: "/reports", label: "Reports & map" }] },
  ],
  EMPLOYEE: [
    {
      items: [
        { href: "/employee", label: "My tasks" },
        { href: "/employee/completed", label: "Completed work" },
      ],
    },
  ],
  MONITOR: [
    {
      items: [
        { href: "/monitor", label: "Monitoring overview" },
        { href: "/monitor/escalations", label: "Overdue & escalations" },
        { href: "/monitor/departments", label: "Department comparison" },
        { href: "/monitor/feedback", label: "Citizen feedback" },
      ],
    },
    {
      title: "Records",
      items: [
        { href: "/complaints", label: "All complaints" },
        { href: "/reports", label: "Reports & map" },
        { href: "/audit", label: "Audit trail" },
      ],
    },
  ],
  SUPER_ADMIN: [
    {
      items: [
        { href: "/admin", label: "System overview" },
        { href: "/complaints", label: "All complaints" },
        { href: "/reports", label: "Reports & map" },
        { href: "/monitor/escalations", label: "Escalations" },
        { href: "/monitor/departments", label: "Department comparison" },
      ],
    },
    {
      title: "Administration",
      items: [
        { href: "/admin/users", label: "Users" },
        { href: "/admin/departments", label: "Departments" },
        { href: "/admin/categories", label: "Categories & routing" },
        { href: "/admin/settings", label: "Settings" },
        { href: "/audit", label: "Audit logs" },
      ],
    },
  ],
};

const COMMON: Section = {
  title: "Account",
  items: [
    { href: "/notifications", label: "Notifications" },
    { href: "/profile", label: "Profile" },
  ],
};

export function SideNav({ role, unread }: { role: Role; unread: number }) {
  const pathname = usePathname();
  const sp = useSearchParams();
  const [open, setOpen] = useState(false);
  const sections = [...NAV[role], COMMON];

  // Longest matching href wins so "/citizen" isn't active on "/citizen/complaints".
  const all = sections.flatMap((s) => s.items.map((i) => i.href.split("?")[0]));
  const activeHref = all
    .filter((h) => pathname === h || pathname.startsWith(h + "/"))
    .sort((a, b) => b.length - a.length)[0];
  const hrefs = sections.flatMap((s) => s.items.map((i) => i.href));

  const queryMatches = (href: string) => {
    const [base, q] = href.split("?");
    if (!q || pathname !== base) return false;
    for (const [k, v] of new URLSearchParams(q)) if (sp.get(k) !== v) return false;
    return true;
  };
  const isActive = (href: string) => {
    if (href.includes("?")) return queryMatches(href);
    if (href !== activeHref) return false;
    // A more specific "?filter" link for the same page wins.
    return !hrefs.some((h) => h.startsWith(href + "?") && queryMatches(h));
  };

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="mb-2 w-full rounded-md bg-white/10 px-3 py-2 text-left text-sm font-medium text-white lg:hidden"
        aria-expanded={open}
      >
        {open ? "Close menu ▲" : "Menu ▼"}
      </button>
      <nav className={`${open ? "block" : "hidden"} space-y-5 lg:block`} aria-label="Main">
        {sections.map((s, i) => (
          <div key={i}>
            {s.title && <p className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400">{s.title}</p>}
            <ul className="space-y-0.5">
              {s.items.map((item) => {
                const active = isActive(item.href);
                return (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      onClick={() => setOpen(false)}
                      className={`flex items-center justify-between rounded-md px-3 py-2 text-sm font-medium transition ${
                        active ? "bg-white text-[#1b3149]" : "text-slate-200 hover:bg-white/10 hover:text-white"
                      }`}
                    >
                      {item.label}
                      {item.href === "/notifications" && unread > 0 && (
                        <span className="rounded-full bg-red-500 px-1.5 py-0.5 text-[10px] font-bold text-white">{unread}</span>
                      )}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </nav>
    </>
  );
}
