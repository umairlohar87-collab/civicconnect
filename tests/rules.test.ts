// Unit tests for core business rules (run: npm test).
import { test } from "node:test";
import assert from "node:assert/strict";
import { canTransition, allowedTransitions } from "../src/lib/workflow";
import { generateTrackingCode, normalizeTrackingCode } from "../src/lib/tracking";
import { suggestCategory, suggestPriority } from "../src/lib/classifier";
import { haversineMeters } from "../src/lib/duplicates";
import { computeDueDate, isOverdue, isWithinDays } from "../src/lib/sla";

test("standard lifecycle transitions are allowed for the right roles", () => {
  assert.ok(canTransition("SUBMITTED", "UNDER_REVIEW", "DEPT_ADMIN"));
  assert.ok(canTransition("UNDER_REVIEW", "ASSIGNED", "DEPT_ADMIN"));
  assert.ok(canTransition("ASSIGNED", "IN_PROGRESS", "EMPLOYEE"));
  assert.ok(canTransition("IN_PROGRESS", "RESOLVED", "EMPLOYEE"));
  assert.ok(canTransition("RESOLVED", "CLOSED", "DEPT_ADMIN"));
  assert.ok(canTransition("CLOSED", "REOPENED", "CITIZEN"));
  assert.ok(canTransition("NEEDS_INFO", "UNDER_REVIEW", "CITIZEN"));
});

test("invalid transitions and wrong roles are rejected", () => {
  assert.equal(canTransition("SUBMITTED", "CLOSED", "DEPT_ADMIN"), false); // skipping steps
  assert.equal(canTransition("IN_PROGRESS", "RESOLVED", "CITIZEN"), false);
  assert.equal(canTransition("RESOLVED", "CLOSED", "EMPLOYEE"), false); // employee can't self-verify
  assert.equal(canTransition("ASSIGNED", "IN_PROGRESS", "MONITOR"), false); // monitors are read-only
  assert.equal(canTransition("REJECTED", "UNDER_REVIEW", "SUPER_ADMIN"), false); // terminal
  assert.equal(canTransition("CLOSED", "IN_PROGRESS", "DEPT_ADMIN"), false); // closed is read-only
  assert.equal(canTransition("NOT_A_STATUS", "CLOSED", "SUPER_ADMIN"), false);
  assert.deepEqual(allowedTransitions("CLOSED", "EMPLOYEE"), []);
});

test("tracking codes are well-formed and unique", () => {
  const codes = new Set(Array.from({ length: 5000 }, generateTrackingCode));
  assert.equal(codes.size, 5000);
  for (const c of codes) assert.match(c, /^CC-[23456789ABCDEFGHJKMNPQRSTVWXYZ]{4}-[23456789ABCDEFGHJKMNPQRSTVWXYZ]{4}$/);
  assert.equal(normalizeTrackingCode("  cc-7kq2-m9xd "), "CC-7KQ2-M9XD");
});

test("due dates scale by priority and overdue is a flag on open complaints", () => {
  const from = new Date("2026-01-01T00:00:00Z");
  const day = 86400000;
  assert.equal(computeDueDate(8, "MEDIUM", from).getTime() - from.getTime(), 8 * day);
  assert.equal(computeDueDate(8, "URGENT", from).getTime() - from.getTime(), 2 * day);
  assert.equal(computeDueDate(1, "URGENT", from).getTime() - from.getTime(), 1 * day); // min 1 day
  const now = new Date("2026-01-10T00:00:00Z");
  const past = new Date("2026-01-05T00:00:00Z");
  assert.ok(isOverdue({ status: "IN_PROGRESS", dueAt: past }, now));
  assert.equal(isOverdue({ status: "CLOSED", dueAt: past }, now), false);
  assert.equal(isOverdue({ status: "REJECTED", dueAt: past }, now), false);
  assert.equal(isOverdue({ status: "ASSIGNED", dueAt: null }, now), false);
  assert.ok(isWithinDays(past, 14, now));
  assert.equal(isWithinDays(past, 2, now), false);
});

test("category suggestion uses keywords; priority hint flags hazards", () => {
  const cats = [
    { id: "road", name: "Road", keywords: "road,pothole,asphalt" },
    { id: "light", name: "Lights", keywords: "streetlight,street light,bulb" },
  ];
  assert.equal(suggestCategory("Huge pothole on the main road", cats)?.id, "road");
  assert.equal(suggestCategory("The street light is broken", cats)?.id, "light");
  assert.equal(suggestCategory("Something unrelated", cats), null);
  assert.equal(suggestPriority("Exposed live wire hanging from pole"), "URGENT");
  assert.equal(suggestPriority("Bench is a bit dirty"), null);
});

test("haversine distance is roughly correct", () => {
  const d = haversineMeters({ lat: 24.86, lng: 67.0 }, { lat: 24.87, lng: 67.0 });
  assert.ok(d > 1100 && d < 1120, String(d)); // ~1.11 km per 0.01° latitude
});
