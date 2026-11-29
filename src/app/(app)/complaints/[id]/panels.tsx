// Role-specific action panels for the complaint detail page.
// Panels are only rendered when the workflow allows the action, and every
// action re-checks permission + transition validity on the server.

import { ActionForm, Field, SubmitButton } from "@/components/forms";
import { Card } from "@/components/ui";
import { isoDay } from "@/lib/format";
import { PRIORITIES, PRIORITY_LABELS } from "@/lib/constants";
import {
  assignAction,
  rejectAction,
  requestInfoAction,
  returnForWorkAction,
  setPriorityAction,
  startReviewAction,
  verifyCloseAction,
} from "@/app/actions/department";
import { acceptTaskAction, addWorkUpdateAction, flagTaskAction, submitResolutionAction } from "@/app/actions/employee";
import { provideInfoAction, requestReopenAction, submitFeedbackAction } from "@/app/actions/citizen";
import { flagFollowUpAction, resolveEscalationAction } from "@/app/actions/monitor";

const Hidden = ({ id }: { id: string }) => <input type="hidden" name="complaintId" value={id} />;
const priorityOptions = PRIORITIES.map((p) => ({ value: p, label: PRIORITY_LABELS[p] }));

// ---------------- Department administrator ----------------

export function AdminPanels({
  c,
  employees,
  suggestedDue,
}: {
  c: { id: string; status: string; priority: string; dueAt: Date | null; currentEmployeeId: string | null };
  employees: { id: string; name: string; jobTitle: string; active: number }[];
  suggestedDue: Date;
}) {
  const reviewable = ["SUBMITTED", "UNDER_REVIEW", "REOPENED"].includes(c.status);
  const working = ["ASSIGNED", "IN_PROGRESS"].includes(c.status);
  const employeeOptions = employees.map((e) => ({
    value: e.id,
    label: `${e.name} — ${e.jobTitle} (${e.active} active)`,
  }));

  return (
    <div className="space-y-4">
      {(c.status === "SUBMITTED" || c.status === "REOPENED") && (
        <Card title="Review" description="Move this complaint into review before deciding.">
          <ActionForm action={startReviewAction}>
            <Hidden id={c.id} />
            <SubmitButton>Start review</SubmitButton>
          </ActionForm>
        </Card>
      )}

      {(reviewable || working) && (
        <Card
          title={working ? "Reassign" : "Accept & assign"}
          description={working ? "Reassignment keeps the previous assignment in the history." : "Assign a field employee, set priority and the target date."}
        >
          {employees.length === 0 ? (
            <p className="text-sm text-amber-700">No active field employees in this department. Ask the super administrator to add staff.</p>
          ) : (
            <ActionForm action={assignAction} className="space-y-3" resetOnSuccess={false}>
              <Hidden id={c.id} />
              <Field as="select" label="Field employee" name="employeeId" options={employeeOptions} defaultValue={c.currentEmployeeId ?? ""} placeholder="Select…" required />
              <div className="grid grid-cols-2 gap-3">
                <Field as="select" label="Priority" name="priority" options={priorityOptions} defaultValue={c.priority} required />
                <Field label="Target date" name="dueAt" type="date" defaultValue={isoDay(c.dueAt ?? suggestedDue)} required />
              </div>
              <Field as="textarea" label="Instructions (optional)" name="notes" rows={2} />
              <SubmitButton>{working ? "Reassign" : "Assign"}</SubmitButton>
            </ActionForm>
          )}
        </Card>
      )}

      {working && (
        <Card title="Priority & target date">
          <ActionForm action={setPriorityAction} className="space-y-3" resetOnSuccess={false}>
            <Hidden id={c.id} />
            <div className="grid grid-cols-2 gap-3">
              <Field as="select" label="Priority" name="priority" options={priorityOptions} defaultValue={c.priority} />
              <Field label="Target date" name="dueAt" type="date" defaultValue={c.dueAt ? isoDay(c.dueAt) : ""} />
            </div>
            <SubmitButton variant="secondary" size="sm">
              Update
            </SubmitButton>
          </ActionForm>
        </Card>
      )}

      {c.status === "RESOLVED" && (
        <Card title="Verify resolution" description="Check the work note and evidence before closing.">
          <ActionForm action={verifyCloseAction} className="space-y-3">
            <Hidden id={c.id} />
            <Field as="textarea" label="Verification note (optional)" name="note" rows={2} />
            <SubmitButton variant="success">Approve & close</SubmitButton>
          </ActionForm>
          <hr className="my-4 border-slate-100" />
          <ActionForm action={returnForWorkAction} className="space-y-3">
            <Hidden id={c.id} />
            <Field as="textarea" label="Return for more work — explanation" name="reason" rows={2} required />
            <SubmitButton variant="secondary">Return to employee</SubmitButton>
          </ActionForm>
        </Card>
      )}

      {reviewable && (
        <Card title="Request information" description="The citizen will be notified and asked to respond.">
          <ActionForm action={requestInfoAction} className="space-y-3">
            <Hidden id={c.id} />
            <Field as="textarea" label="What information is needed?" name="reason" rows={2} required />
            <SubmitButton variant="secondary">Request information</SubmitButton>
          </ActionForm>
        </Card>
      )}

      {(reviewable || c.status === "NEEDS_INFO") && (
        <Card title="Reject" description="The reason will be visible to the citizen.">
          <ActionForm action={rejectAction} className="space-y-3" confirm="Reject this complaint? The citizen will see your reason.">
            <Hidden id={c.id} />
            <Field as="textarea" label="Rejection reason" name="reason" rows={2} required />
            <SubmitButton variant="danger">Reject complaint</SubmitButton>
          </ActionForm>
        </Card>
      )}
    </div>
  );
}

// ---------------- Field employee ----------------

export function EmployeePanels({ c }: { c: { id: string; status: string; requiresEvidence: boolean; categoryName: string } }) {
  return (
    <div className="space-y-4">
      {c.status === "ASSIGNED" && (
        <Card title="New task" description="Accept the task to start work, or flag it if it is not yours to handle.">
          <ActionForm action={acceptTaskAction}>
            <Hidden id={c.id} />
            <SubmitButton variant="success">Accept & start work</SubmitButton>
          </ActionForm>
        </Card>
      )}
      {c.status === "IN_PROGRESS" && (
        <>
          <Card title="Progress update">
            <ActionForm action={addWorkUpdateAction} className="space-y-3">
              <Hidden id={c.id} />
              <Field as="textarea" label="Progress note" name="note" rows={3} required />
              <Field label="Photo (optional)" name="evidence" type="file" accept="image/jpeg,image/png,image/webp" />
              <SubmitButton variant="secondary">Save update</SubmitButton>
            </ActionForm>
          </Card>
          <Card title="Submit for verification" description="A resolution note is required.">
            <ActionForm action={submitResolutionAction} className="space-y-3">
              <Hidden id={c.id} />
              <Field as="textarea" label="Resolution note — what was done?" name="note" rows={3} required />
              <Field
                label={`Evidence photo${c.requiresEvidence ? "" : " (optional)"}`}
                name="evidence"
                type="file"
                accept="image/jpeg,image/png,image/webp"
                required={c.requiresEvidence}
                hint={c.requiresEvidence ? `Required for ${c.categoryName} (unless already uploaded in a progress update).` : undefined}
              />
              <SubmitButton variant="success">Submit completed work</SubmitButton>
            </ActionForm>
          </Card>
        </>
      )}
      {(c.status === "ASSIGNED" || c.status === "IN_PROGRESS") && (
        <Card title="Flag task" description="Wrong department, unsafe, or cannot be done? Return it to the administrator.">
          <ActionForm action={flagTaskAction} className="space-y-3" confirm="Return this task to the department administrator?">
            <Hidden id={c.id} />
            <Field as="textarea" label="Reason" name="reason" rows={2} required />
            <SubmitButton variant="secondary">Flag & return</SubmitButton>
          </ActionForm>
        </Card>
      )}
    </div>
  );
}

// ---------------- Citizen ----------------

export function CitizenPanels({
  c,
  canGiveFeedback,
  canReopen,
  reopenWindowDays,
}: {
  c: { id: string; status: string; infoRequest: string | null };
  canGiveFeedback: boolean;
  canReopen: boolean;
  reopenWindowDays: number;
}) {
  return (
    <div className="space-y-4">
      {c.status === "NEEDS_INFO" && (
        <Card title="Information requested" className="border-amber-300">
          <p className="mb-3 rounded-md bg-amber-50 p-3 text-sm text-amber-900">{c.infoRequest}</p>
          <ActionForm action={provideInfoAction} className="space-y-3">
            <Hidden id={c.id} />
            <Field as="textarea" label="Your response" name="response" rows={3} required />
            <Field label="Additional photos (optional)" name="photos" type="file" accept="image/jpeg,image/png,image/webp" multiple />
            <SubmitButton>Send response</SubmitButton>
          </ActionForm>
        </Card>
      )}
      {canGiveFeedback && (
        <Card title="Rate the outcome" description="Your feedback helps the department improve.">
          <ActionForm action={submitFeedbackAction} className="space-y-3">
            <Hidden id={c.id} />
            <fieldset>
              <legend className="text-sm font-medium text-slate-800">Rating</legend>
              <div className="mt-2 flex gap-2">
                {[1, 2, 3, 4, 5].map((n) => (
                  <label key={n} className="flex cursor-pointer flex-col items-center rounded-md border border-slate-200 px-3 py-2 text-sm has-[:checked]:border-blue-600 has-[:checked]:bg-blue-50">
                    <input type="radio" name="rating" value={n} className="sr-only" required />
                    <span className="text-lg" aria-hidden>
                      {"★".repeat(n)}
                    </span>
                    <span className="text-xs text-slate-600">{n}</span>
                  </label>
                ))}
              </div>
            </fieldset>
            <Field as="textarea" label="Comment (optional)" name="comment" rows={2} />
            <SubmitButton>Submit feedback</SubmitButton>
          </ActionForm>
        </Card>
      )}
      {canReopen && (
        <Card title="Problem not fixed?" description={`You can request reopening within ${reopenWindowDays} days of closure.`}>
          <ActionForm action={requestReopenAction} className="space-y-3" confirm="Request reopening of this complaint?">
            <Hidden id={c.id} />
            <Field as="textarea" label="Why should it be reopened?" name="reason" rows={2} required />
            <SubmitButton variant="secondary">Request reopening</SubmitButton>
          </ActionForm>
        </Card>
      )}
    </div>
  );
}

// ---------------- Monitoring ----------------

export function FollowUpPanel({ complaintId }: { complaintId: string }) {
  return (
    <Card title="Flag for follow-up" description="Escalates to the department administrator.">
      <ActionForm action={flagFollowUpAction} className="space-y-3">
        <Hidden id={complaintId} />
        <Field as="textarea" label="Reason" name="reason" rows={2} required />
        <SubmitButton variant="secondary">Flag for follow-up</SubmitButton>
      </ActionForm>
    </Card>
  );
}

export function ResolveEscalationButton({ escalationId }: { escalationId: string }) {
  return (
    <ActionForm action={resolveEscalationAction}>
      <input type="hidden" name="escalationId" value={escalationId} />
      <SubmitButton variant="secondary" size="sm">
        Mark handled
      </SubmitButton>
    </ActionForm>
  );
}
