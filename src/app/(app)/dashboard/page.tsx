import { redirect } from "next/navigation";
import { requireUser } from "@/lib/auth";
import { ROLE_HOME } from "@/lib/constants";

export default async function DashboardRedirect() {
  const user = await requireUser();
  redirect(ROLE_HOME[user.role]);
}
