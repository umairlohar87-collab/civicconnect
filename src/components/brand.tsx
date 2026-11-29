import Link from "next/link";

export function Logo({ href = "/", light = false }: { href?: string; light?: boolean }) {
  return (
    <Link href={href} className="flex items-center gap-2.5">
      <svg width="30" height="30" viewBox="0 0 32 32" aria-hidden>
        <rect width="32" height="32" rx="7" fill={light ? "#ffffff" : "#1b3149"} />
        <path d="M9 21.5c2-5.5 5-9 7-9s5 3.5 7 9" stroke={light ? "#1b3149" : "#60a5fa"} strokeWidth="2.6" fill="none" strokeLinecap="round" />
        <circle cx="16" cy="10" r="2.6" fill={light ? "#1d4ed8" : "#ffffff"} />
      </svg>
      <span className={`text-lg font-bold tracking-tight ${light ? "text-white" : "text-[#1b3149]"}`}>CivicConnect</span>
    </Link>
  );
}

export function PrototypeNotice() {
  return (
    <p className="text-xs text-slate-500">
      Academic prototype using fictional sample data. Not connected to any government department.
    </p>
  );
}
