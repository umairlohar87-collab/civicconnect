import { unstable_rethrow } from "next/navigation";
import { UploadError } from "./storage";

export type ActionResult = {
  ok: boolean;
  message?: string;
  error?: string;
  fieldErrors?: Record<string, string>;
  /** Echo of submitted values so forms can repopulate after an error. */
  values?: Record<string, string>;
} | null;

/** An error whose message is safe to show to the user. */
export class UserError extends Error {}

export const ok = (message?: string): ActionResult => ({ ok: true, message });
export const fail = (error: string, extra?: Partial<NonNullable<ActionResult>>): ActionResult => ({
  ok: false,
  error,
  ...extra,
});

/** Converts thrown errors into a user-facing ActionResult, letting redirects through. */
export function handleActionError(e: unknown): ActionResult {
  unstable_rethrow(e);
  if (e instanceof UserError || e instanceof UploadError) return fail(e.message);
  if (typeof e === "object" && e && "code" in e && (e as { code: string }).code === "P2025") {
    return fail("This record changed while you were working on it. Refresh the page and try again.");
  }
  console.error("[action error]", e);
  return fail("Something went wrong. Please try again.");
}

export function formValues(fd: FormData): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [k, v] of fd.entries()) if (typeof v === "string" && !k.startsWith("$") && !/password/i.test(k)) out[k] = v;
  return out;
}

export const str = (fd: FormData, k: string) => {
  const v = fd.get(k);
  return typeof v === "string" ? v : "";
};
