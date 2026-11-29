import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { ActionForm, Field, SubmitButton } from "@/components/forms";
import { Alert } from "@/components/ui";
import { loginAction } from "@/app/actions/auth";
import { getCurrentUser } from "@/lib/auth";
import { ROLE_HOME } from "@/lib/constants";

export const metadata: Metadata = { title: "Sign in" };

const DEMO = [
  ["Citizen", "citizen@civicconnect.test"],
  ["Super admin", "admin@civicconnect.test"],
  ["Dept admin (Municipal Works)", "works.admin@civicconnect.test"],
  ["Field employee (Municipal Works)", "works.field1@civicconnect.test"],
  ["Monitoring officer", "monitor@civicconnect.test"],
];

export default async function LoginPage({ searchParams }: { searchParams: Promise<{ next?: string; reset?: string }> }) {
  const user = await getCurrentUser();
  if (user) redirect(ROLE_HOME[user.role]);
  const { next, reset } = await searchParams;

  return (
    <div className="mx-auto grid max-w-5xl gap-8 px-4 py-12 md:grid-cols-2">
      <div className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
        <h1 className="text-2xl font-bold text-[#1b3149]">Sign in</h1>
        <p className="mt-1 text-sm text-slate-600">Citizens and staff use the same sign-in page.</p>
        {reset && (
          <div className="mt-4">
            <Alert tone="success">Your password was reset. Sign in with the new password.</Alert>
          </div>
        )}
        <ActionForm action={loginAction} className="mt-6 space-y-4" resetOnSuccess={false}>
          <input type="hidden" name="next" value={next ?? ""} />
          <Field label="Email" name="email" type="email" autoComplete="email" required />
          <Field label="Password" name="password" type="password" autoComplete="current-password" required />
          <div className="flex items-center justify-between">
            <SubmitButton>Sign in</SubmitButton>
            <Link href="/forgot-password" className="text-sm text-blue-700 hover:underline">
              Forgot password?
            </Link>
          </div>
        </ActionForm>
        <p className="mt-6 text-sm text-slate-600">
          New here?{" "}
          <Link href="/register" className="font-medium text-blue-700 hover:underline">
            Create a citizen account
          </Link>
        </p>
      </div>

      <div className="rounded-lg border border-blue-200 bg-blue-50/60 p-6">
        <h2 className="font-semibold text-[#1b3149]">Demo accounts</h2>
        <p className="mt-1 text-sm text-slate-600">
          All seeded accounts use the password <code className="rounded bg-white px-1.5 py-0.5 font-mono text-xs">Password123!</code>
        </p>
        <ul className="mt-4 space-y-2 text-sm">
          {DEMO.map(([role, email]) => (
            <li key={email} className="rounded-md bg-white px-3 py-2 ring-1 ring-blue-100">
              <p className="font-medium text-slate-900">{role}</p>
              <p className="font-mono text-xs text-slate-600">{email}</p>
            </li>
          ))}
        </ul>
        <p className="mt-4 text-xs text-slate-500">
          Every department has an admin (e.g. water.admin@…) and two field employees (e.g. water.field1@…). See the README for the full list.
        </p>
      </div>
    </div>
  );
}
