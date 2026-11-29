import { db } from "@/lib/db";
import { getCurrentUser } from "@/lib/auth";
import { canViewComplaint } from "@/lib/rbac";
import { readStoredFile } from "@/lib/storage";

// Uploaded photos/evidence are private: served only to users who may view
// the complaint they belong to.
export async function GET(_req: Request, { params }: { params: Promise<{ id: string }> }) {
  const user = await getCurrentUser();
  if (!user) return new Response("Unauthorized", { status: 401 });
  const { id } = await params;

  const file = await db.complaintAttachment.findUnique({
    where: { id },
    include: { complaint: { select: { citizenId: true, departmentId: true, assignments: { select: { employeeId: true } } } } },
  });
  if (!file || !canViewComplaint(user, file.complaint)) return new Response("Not found", { status: 404 });

  try {
    const buf = await readStoredFile(file.filePath);
    return new Response(new Uint8Array(buf), {
      headers: {
        "Content-Type": file.fileType,
        "Content-Length": String(buf.length),
        "Cache-Control": "private, max-age=3600",
        "X-Content-Type-Options": "nosniff",
        "Content-Disposition": `inline; filename="${file.originalName.replace(/"/g, "")}"`,
      },
    });
  } catch {
    return new Response("File missing", { status: 404 });
  }
}
