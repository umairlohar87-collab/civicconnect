import type { Metadata } from "next";
import { ActionForm, Field, SubmitButton } from "@/components/forms";
import { resetPasswordAction } from "@/app/actions/auth";

export const metadata: Metadata = { title: "Choose a new password" };

export default async function ResetPasswordPage({ searchParams }: { searchParams: Promise<{ token?: string }> }) {
  const { token } = await searchParams;
  return (
    <div className="mx-auto max-w-md px-4 py-12">
      <div className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
        <h1 className="text-2xl font-bold text-[#1b3149]">Choose a new password</h1>
        {!token ? (
          <p className="mt-4 text-sm text-red-700">This link is missing its reset token.</p>
        ) : (
          <ActionForm action={resetPasswordAction} className="mt-6 space-y-4" resetOnSuccess={false}>
            <input type="hidden" name="token" value={token} />
            <Field label="New password" name="password" type="password" autoComplete="new-password" required hint="At least 8 characters, including a letter and a number." />
            <Field label="Confirm new password" name="confirmPassword" type="password" autoComplete="new-password" required />
            <SubmitButton className="w-full">Reset password</SubmitButton>
          </ActionForm>
        )}
      </div>
    </div>
  );
}
