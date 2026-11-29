// Private file storage for complaint photos and work evidence.
// Files live OUTSIDE /public and are only served through
// /api/files/[id], which checks the viewer's permission on the complaint.
// Swap this module for Cloudinary/S3 in a real deployment.

import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { randomUUID } from "node:crypto";
import { ALLOWED_IMAGE_TYPES } from "./constants";

const UPLOAD_DIR = path.join(process.cwd(), "storage", "uploads");

const EXT: Record<string, string> = { "image/jpeg": "jpg", "image/png": "png", "image/webp": "webp" };

function sniffImageType(buf: Buffer): string | null {
  if (buf.length >= 3 && buf[0] === 0xff && buf[1] === 0xd8 && buf[2] === 0xff) return "image/jpeg";
  if (buf.length >= 8 && buf.subarray(0, 8).equals(Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])))
    return "image/png";
  if (buf.length >= 12 && buf.toString("ascii", 0, 4) === "RIFF" && buf.toString("ascii", 8, 12) === "WEBP")
    return "image/webp";
  return null;
}

export type SavedFile = { filePath: string; fileType: string; sizeBytes: number; originalName: string };

export class UploadError extends Error {}

/** Validates type (by content, not just extension) and size, then stores privately. */
export async function saveImageUpload(file: File, maxMB: number): Promise<SavedFile> {
  if (file.size === 0) throw new UploadError("The selected file is empty.");
  if (file.size > maxMB * 1024 * 1024) throw new UploadError(`Each image must be ${maxMB} MB or smaller.`);
  const buf = Buffer.from(await file.arrayBuffer());
  const sniffed = sniffImageType(buf);
  if (!sniffed || !(ALLOWED_IMAGE_TYPES as readonly string[]).includes(sniffed)) {
    throw new UploadError("Only JPEG, PNG or WebP images are allowed.");
  }
  await mkdir(UPLOAD_DIR, { recursive: true });
  const name = `${randomUUID()}.${EXT[sniffed]}`;
  await writeFile(path.join(UPLOAD_DIR, name), buf);
  return {
    filePath: name,
    fileType: sniffed,
    sizeBytes: buf.length,
    originalName: file.name.replace(/[^\w.\- ]/g, "_").slice(0, 120) || "image",
  };
}

export async function readStoredFile(filePath: string): Promise<Buffer> {
  // filePath is always a generated "<uuid>.<ext>" name; guard against traversal anyway.
  const safe = path.basename(filePath);
  return readFile(path.join(UPLOAD_DIR, safe));
}

/** Extracts non-empty File entries from a multipart field. */
export function filesFrom(formData: FormData, field: string): File[] {
  return formData
    .getAll(field)
    .filter((v): v is File => typeof v === "object" && v !== null && "size" in v && (v as File).size > 0);
}
