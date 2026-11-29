import Link from "next/link";
import { Logo, PrototypeNotice } from "@/components/brand";
import { buttonClass } from "@/components/ui";
import { getCurrentUser } from "@/lib/auth";
import { ROLE_HOME } from "@/lib/constants";

export default async function PublicLayout({ children }: { children: React.ReactNode }) {
  const user = await getCurrentUser();
  return (
    <div className="flex min-h-screen flex-col bg-white">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3">
          <Logo />
          <nav className="flex items-center gap-1 text-sm sm:gap-2">
            <Link href="/track" className="rounded-md px-3 py-2 font-medium text-slate-700 hover:bg-slate-100">
              Track a complaint
            </Link>
            <Link href="/#faq" className="hidden rounded-md px-3 py-2 font-medium text-slate-700 hover:bg-slate-100 sm:block">
              Help
            </Link>
            {user ? (
              <Link href={ROLE_HOME[user.role]} className={buttonClass("primary")}>
                My dashboard
              </Link>
            ) : (
              <>
                <Link href="/login" className={buttonClass("secondary")}>
                  Sign in
                </Link>
                <Link href="/register" className={`${buttonClass("primary")} hidden sm:inline-flex`}>
                  Register
                </Link>
              </>
            )}
          </nav>
        </div>
      </header>
      <main className="flex-1">{children}</main>
      <footer className="border-t border-slate-200 bg-slate-50">
        <div className="mx-auto flex max-w-6xl flex-col gap-1 px-4 py-6 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-sm font-medium text-slate-700">CivicConnect · Citizen Complaint & Public Service MIS</p>
          <PrototypeNotice />
        </div>
      </footer>
    </div>
  );
}
