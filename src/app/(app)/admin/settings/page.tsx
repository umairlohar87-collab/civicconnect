import type { Metadata } from "next";
import { requireUser } from "@/lib/auth";
import { getSettings } from "@/lib/settings";
import { ActionForm, Field, SubmitButton } from "@/components/forms";
import { Card, PageHeader } from "@/components/ui";
import { saveSettingsAction } from "@/app/actions/admin";

export const metadata: Metadata = { title: "Settings" };

export default async function SettingsPage() {
  await requireUser(["SUPER_ADMIN"]);
  const s = await getSettings();
  return (
    <>
      <PageHeader title="System settings" description="Workflow policy values. Changes are audit-logged." />
      <Card className="max-w-2xl">
        <ActionForm action={saveSettingsAction} className="space-y-4" resetOnSuccess={false}>
          <Field label="Reopening window (days after closure)" name="reopenWindowDays" type="number" min={1} defaultValue={s.reopenWindowDays} required />
          <Field
            label="Duplicate detection radius (metres)"
            name="duplicateRadiusMeters"
            type="number"
            min={1}
            defaultValue={s.duplicateRadiusMeters}
            required
            hint="Open complaints in the same category within this distance are flagged for staff review."
          />
          <Field label="Duplicate detection window (days)" name="duplicateWindowDays" type="number" min={1} defaultValue={s.duplicateWindowDays} required />
          <Field label="Maximum upload size (MB per image)" name="maxUploadMB" type="number" min={1} max={10} defaultValue={s.maxUploadMB} required />
          <p className="text-xs text-slate-500">
            Overdue basis: <strong>calendar days</strong>, applied consistently. Target dates = category target × priority factor (Urgent 0.25, High 0.5, Medium 1, Low 1.5).
          </p>
          <SubmitButton>Save settings</SubmitButton>
        </ActionForm>
      </Card>
    </>
  );
}
