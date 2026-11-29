import type { Metadata } from "next";
import { requireUser } from "@/lib/auth";
import { ActionForm, Field, SubmitButton } from "@/components/forms";
import { Card, DefinitionList, PageHeader } from "@/components/ui";
import { changePasswordAction, updateProfileAction } from "@/app/actions/auth";
import { ROLE_LABELS } from "@/lib/constants";

export const metadata: Metadata = { title: "Profile" };

export default async function ProfilePage() {
  const user = await requireUser();
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader title="Profile" />
      <Card title="Account">
        <DefinitionList
          items={[
            ["Email", user.email],
            ["Role", ROLE_LABELS[user.role]],
            ...(user.departmentName ? ([["Department", user.departmentName]] as [string, string][]) : []),
          ]}
        />
      </Card>
      <Card title="Personal details">
        <ActionForm action={updateProfileAction} className="space-y-4" resetOnSuccess={false}>
          <Field label="Full name" name="fullName" defaultValue={user.fullName} required />
          <Field label="Phone" name="phone" type="tel" defaultValue={user.phone ?? ""} hint="Optional. Only visible to staff handling your complaints." />
          <SubmitButton>Save changes</SubmitButton>
        </ActionForm>
      </Card>
      <Card title="Change password">
        <ActionForm action={changePasswordAction} className="space-y-4">
          <Field label="Current password" name="currentPassword" type="password" autoComplete="current-password" required />
          <Field label="New password" name="newPassword" type="password" autoComplete="new-password" required hint="At least 8 characters, including a letter and a number." />
          <Field label="Confirm new password" name="confirmPassword" type="password" autoComplete="new-password" required />
          <SubmitButton>Change password</SubmitButton>
        </ActionForm>
      </Card>
    </div>
  );
}
