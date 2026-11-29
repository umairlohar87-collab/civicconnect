import Link from "next/link";
import { buttonClass } from "@/components/ui";

export default function NotFound() {
  return (
    <div className="mx-auto max-w-lg px-4 py-24 text-center">
      <p className="text-sm font-semibold uppercase tracking-widest text-slate-500">404</p>
      <h1 className="mt-2 text-2xl font-bold text-[#1b3149]">Page or record not found</h1>
      <p className="mt-2 text-sm text-slate-600">It may not exist, or you may not have permission to view it.</p>
      <Link href="/dashboard" className={`${buttonClass("primary")} mt-6`}>
        Go to my dashboard
      </Link>
    </div>
  );
}
