"use client";

// Generic form wiring for Server Actions:
//  <ActionForm action={serverAction}> ... <Field name="x"/> ... <SubmitButton/> </ActionForm>
// - shows the action's error / success message
// - keeps entered values on error (no automatic form reset)
// - per-field errors via <FieldError name/>
// - optional confirmation prompt for destructive actions

import { createContext, startTransition, useActionState, useContext, useEffect, useId, useRef, type ReactNode } from "react";
import type { ActionResult } from "@/lib/action";
import { buttonClass, cn, inputClass, labelClass } from "./ui";
import { toast } from "./toast";

type Ctx = { state: ActionResult; pending: boolean };
const FormCtx = createContext<Ctx>({ state: null, pending: false });
export const useFormCtx = () => useContext(FormCtx);

export function ActionForm({
  action,
  children,
  className,
  confirm,
  resetOnSuccess = true,
  showSuccess = false,
}: {
  action: (prev: ActionResult, fd: FormData) => Promise<ActionResult>;
  children: ReactNode;
  className?: string;
  confirm?: string;
  resetOnSuccess?: boolean;
  /** Show the success message inline (persistently) instead of as a toast. */
  showSuccess?: boolean;
}) {
  // Toast on success from inside the action wrapper, so it fires even if this
  // form is unmounted by the resulting page refresh.
  const [state, formAction, pending] = useActionState(async (prev: ActionResult, fd: FormData) => {
    const result = await action(prev, fd);
    if (result?.ok && result.message && !showSuccess) toast(result.message);
    return result;
  }, null);
  const ref = useRef<HTMLFormElement>(null);

  useEffect(() => {
    if (state?.ok && resetOnSuccess) ref.current?.reset();
  }, [state, resetOnSuccess]);

  return (
    <FormCtx.Provider value={{ state, pending }}>
      <form
        ref={ref}
        className={className}
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          if (confirm && !window.confirm(confirm)) return;
          const fd = new FormData(e.currentTarget);
          startTransition(() => formAction(fd));
        }}
      >
        {state?.error && (
          <div role="alert" className="mb-3 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
            {state.error}
          </div>
        )}
        {showSuccess && state?.ok && state.message && (
          <div role="status" className="mb-3 break-words rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
            {state.message}
          </div>
        )}
        {children}
      </form>
    </FormCtx.Provider>
  );
}

export function SubmitButton({
  children,
  variant = "primary",
  size = "md",
  className,
}: {
  children: ReactNode;
  variant?: "primary" | "secondary" | "danger" | "success" | "ghost";
  size?: "sm" | "md";
  className?: string;
}) {
  const { pending } = useFormCtx();
  return (
    <button type="submit" disabled={pending} className={cn(buttonClass(variant, size), className)}>
      {pending && <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent" aria-hidden />}
      {children}
    </button>
  );
}

export function FieldError({ name, id }: { name: string; id?: string }) {
  const { state } = useFormCtx();
  const msg = state?.fieldErrors?.[name];
  return msg ? (
    <p id={id ?? `${name}-error`} className="mt-1 text-xs text-red-700">
      {msg}
    </p>
  ) : null;
}

type FieldProps = {
  label: string;
  name: string;
  hint?: ReactNode;
  required?: boolean;
  className?: string;
} & (
  | { as?: "input"; type?: string; defaultValue?: string | number; placeholder?: string; autoComplete?: string; min?: string | number; max?: string | number; step?: string; accept?: string; multiple?: boolean }
  | { as: "textarea"; rows?: number; defaultValue?: string; placeholder?: string }
  | { as: "select"; options: { value: string; label: string }[]; defaultValue?: string; placeholder?: string }
);

/** Labelled input/textarea/select with error display. */
export function Field(props: FieldProps) {
  const { state } = useFormCtx();
  // Unique per instance: several forms on one page may share field names.
  const id = `${props.name}-${useId()}`;
  const err = state?.fieldErrors?.[props.name];
  const common = {
    id,
    name: props.name,
    required: props.required,
    "aria-invalid": !!err || undefined,
    "aria-describedby": err ? `${id}-error` : undefined,
    className: cn(inputClass, err && "border-red-400"),
  };
  let control: ReactNode;
  if (props.as === "textarea") {
    control = <textarea {...common} rows={props.rows ?? 4} defaultValue={props.defaultValue} placeholder={props.placeholder} />;
  } else if (props.as === "select") {
    control = (
      <select {...common} defaultValue={props.defaultValue ?? ""}>
        {props.placeholder !== undefined && <option value="">{props.placeholder}</option>}
        {props.options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    );
  } else {
    const p = props as Extract<FieldProps, { as?: "input" }>;
    control = (
      <input
        {...common}
        type={p.type ?? "text"}
        defaultValue={p.defaultValue}
        placeholder={p.placeholder}
        autoComplete={p.autoComplete}
        min={p.min}
        max={p.max}
        step={p.step}
        accept={p.accept}
        multiple={p.multiple}
        className={p.type === "file" ? "block w-full text-sm text-slate-700 file:mr-3 file:rounded-md file:border-0 file:bg-slate-100 file:px-3 file:py-2 file:text-sm file:font-medium hover:file:bg-slate-200" : common.className}
      />
    );
  }
  return (
    <div className={props.className}>
      <label htmlFor={id} className={labelClass}>
        {props.label}
        {props.required && <span className="text-red-600"> *</span>}
      </label>
      <div className="mt-1">{control}</div>
      {props.hint && !err && <p className="mt-1 text-xs text-slate-500">{props.hint}</p>}
      <FieldError name={props.name} id={`${id}-error`} />
    </div>
  );
}
