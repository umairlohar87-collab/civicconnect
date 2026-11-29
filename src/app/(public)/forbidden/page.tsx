import Link from "next/link";
import { buttonClass } from "@/components/ui";

export default function ForbiddenPage() {
  return (
    <div className="mx-auto max-w-lg px-4 py-20 text-center">
      <p className="text-sm font-semibold uppercase tracking-widest text-red-700">403 · Access denied</p>
      <h1 className="mt-2 text-2xl font-bold text-[#1b3149]">You don&apos;t have permission to view this page</h1>
      <p className="mt-2 text-sm text-slate-600">Your role does not include access to this area or record.</p>
      <Link href="/dashboard" className={`${buttonClass("primary")} mt-6`}>
        Go to my dashboard
      </Link>
    </div>
  );
}
