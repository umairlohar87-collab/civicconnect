"use server";

import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";
import { Prisma } from "@prisma/client";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { audit } from "@/lib/audit";
import { rateLimit } from "@/lib/ratelimit";
import { generateTrackingCode } from "@/lib/tracking";
import { filesFrom, saveImageUpload, type SavedFile } from "@/lib/storage";
import { computeDueDate } from "@/lib/sla";
import { findPossibleDuplicate } from "@/lib/duplicates";
import { getNumberSetting } from "@/lib/settings";
import { departmentAdminIds, notify } from "@/lib/notify";
import { transition } from "@/lib/complaint-service";
import { fail, formValues, handleActionError, ok, str, UserError, type ActionResult } from "@/lib/action";
import { complaintSchema, feedbackSchema, fieldErrors, reasonSchema } from "@/lib/validation";
import type { Priority } from "@/lib/constants";

const MAX_PHOTOS = 3;

export async function submitComplaintAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  let complaintId: string;
  try {
    const user = await requireUser(["CITIZEN"]);
    const rl = rateLimit(`submit:${user.id}`, 5, 10 * 60 * 1000);
    if (!rl.ok) return fail(`You are submitting too quickly. Please wait ${Math.ceil(rl.retryAfterSec / 60)} min.`);

    const parsed = complaintSchema.safeParse(Object.fromEntries(fd));
    if (!parsed.success)
      return fail("Please fix the highlighted fields.", { fieldErrors: fieldErrors(parsed.error), values: formValues(fd) });
    const data = parsed.data;

    const category = await db.category.findFirst({
      where: { id: data.categoryId, isActive: true, department: { isActive: true } },
    });
    if (!category) return fail("Choose a valid category.", { fieldErrors: { categoryId: "Invalid category." }, values: formValues(fd) });

    const photos = filesFrom(fd, "photos");
    if (photos.length > MAX_PHOTOS) return fail(`You can attach at most ${MAX_PHOTOS} photos.`, { values: formValues(fd) });
    const maxMB = await getNumberSetting("maxUploadMB");
    const saved: SavedFile[] = [];
    for (const p of photos) saved.push(await saveImageUpload(p, maxMB));

    const duplicateOf = await findPossibleDuplicate({
      categoryId: category.id,
      area: data.area,
      title: data.title,
      latitude: data.latitude,
      longitude: data.longitude,
    });

    const priority = category.defaultPriority as Priority;
    const now = new Date();

    // Retry on the (astronomically unlikely) tracking-code collision.
    let created: { id: string; trackingCode: string } | null = null;
    for (let attempt = 0; attempt < 5 && !created; attempt++) {
      try {
        created = await db.$transaction(async (tx) => {
          const c = await tx.complaint.create({
            data: {
              trackingCode: generateTrackingCode(),
              citizenId: user.id,
              categoryId: category.id,
              departmentId: category.departmentId, // routing via admin-managed mapping
              title: data.title,
              description: data.description,
              area: data.area,
              addressText: data.addressText,
              latitude: data.latitude,
              longitude: data.longitude,
              priority,
              status: "SUBMITTED",
              dueAt: computeDueDate(category.slaDays, priority, now),
              possibleDuplicateOfId: duplicateOf,
              attachments: {
                create: saved.map((s) => ({ ...s, kind: "COMPLAINT_PHOTO", uploadedById: user.id })),
              },
            },
          });
          await tx.statusHistory.create({
            data: { complaintId: c.id, oldStatus: null, newStatus: "SUBMITTED", changedById: user.id, reason: "Complaint submitted by citizen" },
          });
          await notify(
            [user.id],
            {
              title: "Complaint received",
              message: `Your complaint "${c.title}" was received. Tracking reference: ${c.trackingCode}.`,
              eventType: "SUBMITTED",
              complaintId: c.id,
            },
            tx,
          );
          await notify(
            await departmentAdminIds(category.departmentId, tx),
            {
              title: `New complaint ${c.trackingCode}`,
              message: `A new "${category.name}" complaint in ${c.area} is waiting for review.${duplicateOf ? " Possible duplicate flagged." : ""}`,
              eventType: "SUBMITTED",
              complaintId: c.id,
            },
            tx,
          );
          await audit(user.id, "COMPLAINT_SUBMITTED", "Complaint", c.id, { category: category.name, photos: saved.length }, tx);
          return c;
        });
      } catch (e) {
        if (e instanceof Prisma.PrismaClientKnownRequestError && e.code === "P2002") continue;
        throw e;
      }
    }
    if (!created) throw new Error("Could not generate a unique tracking code.");
    complaintId = created.id;
  } catch (e) {
    return handleActionError(e);
  }
  redirect(`/complaints/${complaintId}?created=1`);
}

async function loadOwn(complaintId: string, citizenId: string) {
  const c = await db.complaint.findUnique({ where: { id: complaintId } });
  if (!c || c.citizenId !== citizenId) throw new UserError("Complaint not found.");
  return c;
}

export async function provideInfoAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const user = await requireUser(["CITIZEN"]);
    const c = await loadOwn(str(fd, "complaintId"), user.id);
    const response = reasonSchema("Your response", 5).safeParse(str(fd, "response"));
    if (!response.success) return fail(response.error.issues[0].message);

    const photos = filesFrom(fd, "photos").slice(0, MAX_PHOTOS);
    const maxMB = await getNumberSetting("maxUploadMB");
    const saved: SavedFile[] = [];
    for (const p of photos) saved.push(await saveImageUpload(p, maxMB));

    await db.$transaction(async (tx) => {
      await transition(tx, {
        complaint: c,
        to: "UNDER_REVIEW",
        actor: user,
        reason: `Citizen provided information: ${response.data}`,
        data: {
          infoRequest: null,
          attachments: { create: saved.map((s) => ({ ...s, kind: "COMPLAINT_PHOTO", uploadedById: user.id })) },
        },
      });
      await notify(
        await departmentAdminIds(c.departmentId, tx),
        {
          title: `Information provided – ${c.trackingCode}`,
          message: "The citizen responded to your information request. The complaint is back in the review queue.",
          eventType: "STATUS_CHANGED",
          complaintId: c.id,
        },
        tx,
      );
    });
    revalidatePath(`/complaints/${c.id}`);
    return ok("Thank you. Your response was sent to the department.");
  } catch (e) {
    return handleActionError(e);
  }
}

export async function submitFeedbackAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const user = await requireUser(["CITIZEN"]);
    const parsed = feedbackSchema.safeParse(Object.fromEntries(fd));
    if (!parsed.success) return fail(parsed.error.issues[0].message);
    const c = await loadOwn(parsed.data.complaintId, user.id);
    if (c.status !== "CLOSED") return fail("Feedback can be given once the complaint is closed.");

    const existing = await db.feedback.findUnique({
      where: { complaintId_cycle: { complaintId: c.id, cycle: c.reopenCount } },
    });
    if (existing) return fail("You have already given feedback for this resolution.");

    await db.$transaction(async (tx) => {
      const f = await tx.feedback.create({
        data: {
          complaintId: c.id,
          citizenId: user.id,
          rating: parsed.data.rating,
          comment: parsed.data.comment ?? null,
          cycle: c.reopenCount,
        },
      });
      await notify(
        await departmentAdminIds(c.departmentId, tx),
        {
          title: `Feedback received – ${c.trackingCode}`,
          message: `The citizen rated the resolution ${parsed.data.rating}/5.`,
          eventType: "FEEDBACK",
          complaintId: c.id,
        },
        tx,
      );
      await audit(user.id, "FEEDBACK_SUBMITTED", "Feedback", f.id, { rating: parsed.data.rating }, tx);
    });
    revalidatePath(`/complaints/${c.id}`);
    return ok("Thank you for your feedback.");
  } catch (e) {
    return handleActionError(e);
  }
}

export async function requestReopenAction(_prev: ActionResult, fd: FormData): Promise<ActionResult> {
  try {
    const user = await requireUser(["CITIZEN"]);
    const c = await loadOwn(str(fd, "complaintId"), user.id);
    const reason = reasonSchema("Reason", 10).safeParse(str(fd, "reason"));
    if (!reason.success) return fail(reason.error.issues[0].message);
    if (c.status !== "CLOSED") return fail("Only closed complaints can be reopened.");

    const windowDays = await getNumberSetting("reopenWindowDays");
    if (!c.closedAt || Date.now() - c.closedAt.getTime() > windowDays * 86400000) {
      return fail(`Reopening is only allowed within ${windowDays} days of closure. Please submit a new complaint.`);
    }
    const category = await db.category.findUniqueOrThrow({ where: { id: c.categoryId } });

    await db.$transaction(async (tx) => {
      // History is preserved: we only append a new status entry.
      await transition(tx, {
        complaint: c,
        to: "REOPENED",
        actor: user,
        reason: reason.data,
        data: {
          reopenCount: { increment: 1 },
          closedAt: null,
          resolvedAt: null,
          dueAt: computeDueDate(category.slaDays, c.priority as Priority),
        },
      });
      await notify(
        await departmentAdminIds(c.departmentId, tx),
        {
          title: `Reopened – ${c.trackingCode}`,
          message: `The citizen requested reopening: "${reason.data.slice(0, 140)}"`,
          eventType: "REOPENED",
          complaintId: c.id,
        },
        tx,
      );
    });
    revalidatePath(`/complaints/${c.id}`);
    return ok("Your complaint has been reopened and sent back to the department.");
  } catch (e) {
    return handleActionError(e);
  }
}
