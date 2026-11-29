import type { Metadata } from "next";
import Link from "next/link";
import { ActionForm, Field, SubmitButton } from "@/components/forms";
import { registerAction } from "@/app/actions/auth";

export const metadata: Metadata = { title: "Register" };

export default function RegisterPage() {
  return (
    <div className="mx-auto max-w-md px-4 py-12">
      <div className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
        <h1 className="text-2xl font-bold text-[#1b3149]">Create a citizen account</h1>
        <p className="mt-1 text-sm text-slate-600">We only collect what is needed to process and follow up on your complaints.</p>
        <ActionForm action={registerAction} className="mt-6 space-y-4" resetOnSuccess={false}>
          <Field label="Full name" name="fullName" autoComplete="name" required />
          <Field label="Email" name="email" type="email" autoComplete="email" required />
          <Field label="Phone" name="phone" type="tel" autoComplete="tel" hint="Optional. Never shown publicly." />
          <Field label="Password" name="password" type="password" autoComplete="new-password" required hint="At least 8 characters, including a letter and a number." />
          <Field label="Confirm password" name="confirmPassword" type="password" autoComplete="new-password" required />
          <SubmitButton className="w-full">Create account</SubmitButton>
        </ActionForm>
        <p className="mt-6 text-sm text-slate-600">
          Already registered?{" "}
          <Link href="/login" className="font-medium text-blue-700 hover:underline">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
