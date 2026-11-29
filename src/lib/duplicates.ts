// Advanced module 14: flag possibly-duplicate complaints for STAFF REVIEW.
// It never merges or rejects anything automatically.

import { db } from "./db";
import { FINAL_STATUSES } from "./constants";
import { getNumberSetting } from "./settings";

export function haversineMeters(a: { lat: number; lng: number }, b: { lat: number; lng: number }): number {
  const R = 6371000;
  const toRad = (d: number) => (d * Math.PI) / 180;
  const dLat = toRad(b.lat - a.lat);
  const dLng = toRad(b.lng - a.lng);
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(toRad(a.lat)) * Math.cos(toRad(b.lat)) * Math.sin(dLng / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}

function tokens(s: string): Set<string> {
  return new Set(
    s
      .toLowerCase()
      .split(/[^a-z0-9]+/)
      .filter((w) => w.length > 3),
  );
}

function similarity(a: string, b: string): number {
  const A = tokens(a);
  const B = tokens(b);
  if (A.size === 0 || B.size === 0) return 0;
  let inter = 0;
  for (const w of A) if (B.has(w)) inter++;
  return inter / Math.min(A.size, B.size);
}

export async function findPossibleDuplicate(input: {
  categoryId: string;
  area: string;
  title: string;
  latitude: number | null;
  longitude: number | null;
}): Promise<string | null> {
  const [radius, windowDays] = await Promise.all([
    getNumberSetting("duplicateRadiusMeters"),
    getNumberSetting("duplicateWindowDays"),
  ]);
  const since = new Date(Date.now() - windowDays * 86400000);
  const candidates = await db.complaint.findMany({
    where: {
      categoryId: input.categoryId,
      createdAt: { gte: since },
      status: { notIn: FINAL_STATUSES as string[] },
    },
    select: { id: true, area: true, title: true, latitude: true, longitude: true },
    orderBy: { createdAt: "desc" },
    take: 100,
  });

  for (const c of candidates) {
    if (input.latitude != null && input.longitude != null && c.latitude != null && c.longitude != null) {
      const d = haversineMeters({ lat: input.latitude, lng: input.longitude }, { lat: c.latitude, lng: c.longitude });
      if (d <= radius) return c.id;
    } else if (c.area === input.area && similarity(c.title, input.title) >= 0.5) {
      return c.id;
    }
  }
  return null;
}
