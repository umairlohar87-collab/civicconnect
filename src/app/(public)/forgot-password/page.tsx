import type { Metadata } from "next";
import Link from "next/link";
import { ActionForm, Field, SubmitButton } from "@/components/forms";
import { forgotPasswordAction } from "@/app/actions/auth";

export const metadata: Metadata = { title: "Reset password" };

export default function ForgotPasswordPage() {
  return (
    <div className="mx-auto max-w-md px-4 py-12">
      <div className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
        <h1 className="text-2xl font-bold text-[#1b3149]">Forgot your password?</h1>
        <p className="mt-1 text-sm text-slate-600">Enter your email and we&apos;ll send a reset link valid for 30 minutes.</p>
        <ActionForm action={forgotPasswordAction} className="mt-6 space-y-4" showSuccess>
          <Field label="Email" name="email" type="email" autoComplete="email" required />
          <SubmitButton className="w-full">Send reset link</SubmitButton>
        </ActionForm>
        <p className="mt-4 text-xs text-slate-500">
          Prototype note: email delivery is simulated. The link is printed in the server console (and shown on screen when DEMO_SHOW_RESET_LINK=true).
        </p>
        <p className="mt-6 text-sm">
          <Link href="/login" className="text-blue-700 hover:underline">
            ← Back to sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
