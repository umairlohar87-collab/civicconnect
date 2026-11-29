"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { db } from "@/lib/db";
import { requireUser } from "@/lib/auth";

export async function markAllReadAction() {
  const user = await requireUser();
  await db.notification.updateMany({ where: { userId: user.id, isRead: false }, data: { isRead: true } });
  revalidatePath("/", "layout");
}

/** Marks one notification read (only if it belongs to the user) and opens its complaint. */
export async function openNotificationAction(fd: FormData) {
  const user = await requireUser();
  const id = String(fd.get("id") ?? "");
  const n = await db.notification.findFirst({ where: { id, userId: user.id } });
  if (!n) redirect("/notifications");
  await db.notification.update({ where: { id: n.id }, data: { isRead: true } });
  revalidatePath("/", "layout");
  redirect(n.complaintId ? `/complaints/${n.complaintId}` : "/notifications");
}
