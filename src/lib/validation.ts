import { z } from "zod";
import { AREA_NAMES, PRIORITIES, ROLES } from "./constants";

const trimmed = (min: number, max: number, label: string) =>
  z
    .string({ error: `${label} is required.` })
    .trim()
    .min(min, min <= 1 ? `${label} is required.` : `${label} must be at least ${min} characters.`)
    .max(max, `${label} must be at most ${max} characters.`);

const optionalText = (max: number) =>
  z
    .string()
    .trim()
    .max(max)
    .optional()
    .transform((v) => (v ? v : undefined));

export const passwordSchema = z
  .string()
  .min(8, "Password must be at least 8 characters.")
  .max(128)
  .regex(/[A-Za-z]/, "Password must contain a letter.")
  .regex(/[0-9]/, "Password must contain a number.");

export const registerSchema = z
  .object({
    fullName: trimmed(2, 100, "Full name"),
    email: z.string().trim().toLowerCase().email("Enter a valid email address."),
    phone: z
      .string()
      .trim()
      .regex(/^[+0-9 ()-]{7,20}$/, "Enter a valid phone number.")
      .optional()
      .or(z.literal("").transform(() => undefined)),
    password: passwordSchema,
    confirmPassword: z.string(),
  })
  .refine((d) => d.password === d.confirmPassword, { message: "Passwords do not match.", path: ["confirmPassword"] });

export const loginSchema = z.object({
  email: z.string().trim().toLowerCase().email("Enter a valid email address."),
  password: z.string().min(1, "Password is required."),
});

const coord = (min: number, max: number) =>
  z
    .string()
    .optional()
    .transform((v) => (v && v.trim() !== "" ? Number(v) : null))
    .refine((v) => v === null || (Number.isFinite(v) && v >= min && v <= max), "Invalid coordinate.");

export const complaintSchema = z.object({
  title: trimmed(5, 120, "Title"),
  description: trimmed(15, 2000, "Description"),
  categoryId: z.string().min(1, "Choose a category."),
  area: z.enum(AREA_NAMES as [string, ...string[]], { error: "Choose an area." }),
  addressText: trimmed(5, 300, "Location description"),
  latitude: coord(-90, 90),
  longitude: coord(-180, 180),
});

export const reasonSchema = (label = "Reason", min = 5) => trimmed(min, 1000, label);

export const assignSchema = z.object({
  complaintId: z.string().min(1),
  employeeId: z.string().min(1, "Choose an employee."),
  priority: z.enum(PRIORITIES),
  dueAt: z
    .string()
    .min(1, "Choose a target date.")
    .transform((v) => new Date(`${v}T23:59:59`))
    .refine((d) => !Number.isNaN(d.getTime()), "Invalid target date."),
  notes: optionalText(500),
});

export const feedbackSchema = z.object({
  complaintId: z.string().min(1),
  rating: z.coerce.number({ error: "Choose a rating." }).int().min(1, "Choose a rating.").max(5, "Choose a rating."),
  comment: optionalText(1000),
});

export const departmentSchema = z.object({
  name: trimmed(2, 100, "Name"),
  description: optionalText(500),
  contactDetails: optionalText(200),
});

export const categorySchema = z.object({
  name: trimmed(2, 100, "Name"),
  description: optionalText(500),
  departmentId: z.string().min(1, "Choose a department."),
  defaultPriority: z.enum(PRIORITIES),
  slaDays: z.coerce.number().int().min(1, "SLA must be at least 1 day.").max(365),
  requiresEvidence: z
    .string()
    .optional()
    .transform((v) => v === "on"),
  keywords: optionalText(500),
});

export const staffUserSchema = z.object({
  fullName: trimmed(2, 100, "Full name"),
  email: z.string().trim().toLowerCase().email("Enter a valid email address."),
  phone: optionalText(20),
  role: z.enum(ROLES),
  departmentId: optionalText(100),
  jobTitle: optionalText(100),
  password: passwordSchema,
});

export const profileSchema = z.object({
  fullName: trimmed(2, 100, "Full name"),
  phone: z
    .string()
    .trim()
    .regex(/^[+0-9 ()-]{7,20}$/, "Enter a valid phone number.")
    .optional()
    .or(z.literal("").transform(() => undefined)),
});

export function firstError(err: z.ZodError): string {
  return err.issues[0]?.message ?? "Invalid input.";
}

export function fieldErrors(err: z.ZodError): Record<string, string> {
  const out: Record<string, string> = {};
  for (const i of err.issues) {
    const k = String(i.path[0] ?? "_");
    if (!out[k]) out[k] = i.message;
  }
  return out;
}
