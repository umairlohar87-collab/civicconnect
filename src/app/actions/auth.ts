"use server";

import bcrypt from "bcryptjs";
import { createHash, randomBytes } from "node:crypto";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";
import { db } from "@/lib/db";
import { createSession, destroySession } from "@/lib/session";
import { requireUser } from "@/lib/auth";
import { audit } from "@/lib/audit";
import { rateLimit } from "@/lib/ratelimit";
import { ROLE_HOME, type Role } from "@/lib/constants";
import { fail, formValues, handleActionError, ok, str, type ActionResult } from "@/lib/action";
import { fieldErrors, loginSchema, passwordSchema, profileSchema, registerSchema } from "@/lib/validation";

async function clientIp() {
  const h = await headers();
  return h.get("x-forwarded-for")?.split(",")[0]?.trim() || h.get("x-real-ip") || "local";
}

export async function registerAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const rl = rateLimit(`register:${await clientIp()}`, 10, 60 * 60 * 1000);
    if (!rl.ok) return fail(`Too many registrations from this network. Try again in ${rl.retryAfterSec}s.`);

    const parsed = registerSchema.safeParse(Object.fromEntries(fd));
    if (!parsed.success)
      return fail("Please fix the highlighted fields.", { fieldErrors: fieldErrors(parsed.error), values: formValues(fd) });

    const { fullName, email, phone, password } = parsed.data;
    const exists = await db.user.findUnique({ where: { email } });
    if (exists)
      return fail("An account with this email already exists.", {
        fieldErrors: { email: "Email already registered." },
        values: formValues(fd),
      });

    const user = await db.user.create({
      data: { fullName, email, phone: phone ?? null, passwordHash: await bcrypt.hash(password, 10), role: "CITIZEN" },
    });
    await audit(user.id, "REGISTER", "User", user.id);
    await createSession(user.id);
  } catch (e) {
    return handleActionError(e);
  }
  redirect("/citizen");
}

export async function loginAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  let role: Role;
  try {
    const parsed = loginSchema.safeParse(Object.fromEntries(fd));
    if (!parsed.success) return fail("Enter your email and password.", { values: formValues(fd) });
    const { email, password } = parsed.data;

    const rl = rateLimit(`login:${await clientIp()}:${email}`, 8, 15 * 60 * 1000);
    if (!rl.ok) return fail(`Too many sign-in attempts. Try again in ${Math.ceil(rl.retryAfterSec / 60)} min.`);

    const user = await db.user.findUnique({ where: { email } });
    // Compare against a dummy hash when the user doesn't exist to keep timing similar.
    const valid = await bcrypt.compare(password, user?.passwordHash ?? "$2b$10$CwTycUXWue0Thq9StjUM0uJ8DPLKXt1FYlwYpQW9G1VHzXo1n3uS6");
    if (!user || !valid) {
      await audit(user?.id ?? null, "LOGIN_FAILED", "User", user?.id ?? null);
      return fail("Incorrect email or password.", { values: formValues(fd) });
    }
    if (!user.isActive) return fail("This account has been deactivated. Contact the administrator.");

    await createSession(user.id);
    await audit(user.id, "LOGIN", "User", user.id);
    role = user.role as Role;
  } catch (e) {
    return handleActionError(e);
  }
  const next = str(fd, "next");
  redirect(next.startsWith("/") && !next.startsWith("//") ? next : ROLE_HOME[role]);
}

export async function logoutAction() {
  await destroySession();
  redirect("/login");
}

export async function forgotPasswordAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const email = str(fd, "email").trim().toLowerCase();
    if (!email) return fail("Enter your email address.");
    const rl = rateLimit(`forgot:${await clientIp()}`, 5, 15 * 60 * 1000);
    if (!rl.ok) return fail("Too many requests. Try again later.");

    const user = await db.user.findUnique({ where: { email } });
    const generic = "If an account exists for that email, a password reset link has been sent.";
    if (!user || !user.isActive) return ok(generic);

    const token = randomBytes(32).toString("hex");
    await db.passwordResetToken.create({
      data: {
        userId: user.id,
        tokenHash: createHash("sha256").update(token).digest("hex"),
        expiresAt: new Date(Date.now() + 30 * 60 * 1000),
      },
    });
    await audit(user.id, "PASSWORD_RESET_REQUESTED", "User", user.id);

    const link = `/reset-password?token=${token}`;
    console.log(`[CivicConnect] Password reset link for ${email}: ${link}`);
    // Prototype: email delivery is simulated. In demo mode the link is shown on screen.
    if (process.env.DEMO_SHOW_RESET_LINK === "true") return ok(`${generic} (Demo mode link: ${link})`);
    return ok(generic);
  } catch (e) {
    return handleActionError(e);
  }
}

export async function resetPasswordAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const token = str(fd, "token");
    const pw = passwordSchema.safeParse(str(fd, "password"));
    if (!pw.success) return fail(pw.error.issues[0].message);
    if (str(fd, "password") !== str(fd, "confirmPassword")) return fail("Passwords do not match.");

    const rec = await db.passwordResetToken.findUnique({
      where: { tokenHash: createHash("sha256").update(token).digest("hex") },
    });
    if (!rec || rec.usedAt || rec.expiresAt < new Date()) return fail("This reset link is invalid or has expired.");

    await db.$transaction([
      db.user.update({ where: { id: rec.userId }, data: { passwordHash: await bcrypt.hash(pw.data, 10) } }),
      db.passwordResetToken.update({ where: { id: rec.id }, data: { usedAt: new Date() } }),
    ]);
    await audit(rec.userId, "PASSWORD_RESET", "User", rec.userId);
  } catch (e) {
    return handleActionError(e);
  }
  redirect("/login?reset=1");
}

export async function updateProfileAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const user = await requireUser();
    const parsed = profileSchema.safeParse(Object.fromEntries(fd));
    if (!parsed.success) return fail("Please fix the highlighted fields.", { fieldErrors: fieldErrors(parsed.error) });
    await db.user.update({
      where: { id: user.id },
      data: { fullName: parsed.data.fullName, phone: parsed.data.phone ?? null },
    });
    await audit(user.id, "PROFILE_UPDATED", "User", user.id);
    revalidatePath("/profile");
    return ok("Profile updated.");
  } catch (e) {
    return handleActionError(e);
  }
}

export async function changePasswordAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const user = await requireUser();
    const record = await db.user.findUniqueOrThrow({ where: { id: user.id } });
    if (!(await bcrypt.compare(str(fd, "currentPassword"), record.passwordHash)))
      return fail("Current password is incorrect.");
    const pw = passwordSchema.safeParse(str(fd, "newPassword"));
    if (!pw.success) return fail(pw.error.issues[0].message);
    if (str(fd, "newPassword") !== str(fd, "confirmPassword")) return fail("New passwords do not match.");
    await db.user.update({ where: { id: user.id }, data: { passwordHash: await bcrypt.hash(pw.data, 10) } });
    await audit(user.id, "PASSWORD_CHANGED", "User", user.id);
    return ok("Password changed.");
  } catch (e) {
    return handleActionError(e);
  }
}
