# CivicConnect

**Citizen Complaint & Public Service Management Information System** — an academic prototype built from the *CivicConnect Project Plan*.

Citizens submit public-service complaints. The system routes each complaint to the responsible department, where staff review, assign, resolve and verify it. Managers then use reports to monitor service delivery.

> Academic prototype using **fictional sample data**. It is not connected to any government department.

---

## Quick start

Requires **Node.js 20+**. The default database is SQLite, so there is nothing else to install.

```bash
cd civicconnect
npm install
cp .env.example .env          # then set SESSION_SECRET to a long random string
npm run setup                 # create database + load demo data
npm run dev                   # http://localhost:3000
```

To run a production build instead: `npm run build && npm start`.

Other useful commands:

| Command | Purpose |
|---|---|
| `npm run db:seed` | Wipe all data and reload the demo data |
| `npm run db:studio` | Browse the database in Prisma Studio |
| `npm test` | Unit tests for the business rules |
| `npm run typecheck` / `npm run lint` | Static checks |

## Demo accounts

Every account uses the password **`Password123!`**

| Role | Email |
|---|---|
| Citizen | `citizen@civicconnect.test` (more: `bilal@`, `sana@`, `usman@` … `@civicconnect.test`) |
| Super Administrator | `admin@civicconnect.test` |
| Monitoring Officer | `monitor@civicconnect.test` |
| Department Administrator | `<dept>.admin@civicconnect.test` |
| Field Employee | `<dept>.field1@civicconnect.test`, `<dept>.field2@civicconnect.test` |

`<dept>` is one of `water`, `waste`, `works`, `electric`, `parks`, `general`.

## Live demonstration script (plan §14)

1. Sign in as **citizen@**. Go to **Submit complaint** and type *"Large pothole on University Road…"*. The system suggests **Road Maintenance**; click **Use this**. Pick an area, click the map to pin the spot, attach a photo and submit. Note the **tracking reference** it gives you.
2. Sign in as **works.admin@**. Open the complaint from the **Review queue**, click **Start review**, choose an employee, set the priority and target date, then **Assign**.
3. Sign in as **works.field1@**. Open the task under **My tasks**, click **Accept & start work**, and add a progress update. Then **Submit completed work** with a resolution note and an evidence photo. Road Maintenance requires evidence, so try submitting without one first to see the rule enforced.
4. Back as **works.admin@**, click **Approve & close**.
5. Back as **citizen@**, check the notification, the status timeline and the feedback form. Optionally, request reopening.
6. As **admin@** or **monitor@**, open **Reports & map**, the department comparison and the audit trail. Export a CSV.

Anyone can check status without signing in at `/track?code=CC-XXXX-XXXX`. This page shows the status only and no personal details.

## Architecture

The app is a modular monolith (plan §11), built as one Next.js application.

```
src/
  app/
    (public)/          landing + public stats, track, login, register, password reset
    (app)/             signed-in shell; role-specific areas:
      citizen/         dashboard, my complaints, submit form
      department/      dept dashboard, employees
      employee/        my tasks, completed work
      monitor/         overview, escalations, department comparison, feedback
      admin/           overview, users, departments, categories & routing, settings
      complaints/      filterable list + detail page (the workflow hub for all roles)
      reports/         MIS/DSS dashboard, charts, map
      audit/           audit trail
    actions/           Server Actions = application layer (auth, citizen, department,
                       employee, monitor, admin, notifications)
    api/files/[id]     authorised file download
    api/reports/export CSV export
  lib/
    workflow.ts        status state machine (allowed transitions × roles)
    complaint-service  transition(): validate → update → history → audit
    rbac.ts            record scoping per role
    auth.ts, session.ts  signed httpOnly session cookie, requireUser(roles)
    sla.ts             due dates, overdue flag, escalation sweep
    duplicates.ts      possible-duplicate flagging (category + distance + time)
    classifier.ts      category/priority suggestions (human confirms)
    reports.ts         dashboard metrics with stated definitions
    storage.ts         private image storage with content-type sniffing
    notify.ts, audit.ts, validation.ts (Zod), ratelimit.ts, settings.ts
prisma/
  schema.prisma        13 tables from plan §9 + settings + reset tokens
  seed.ts              fictional Karachi demo data, generated through the workflow
tests/rules.test.ts    unit tests for the business rules
```

**Stack:** Next.js 16 (App Router, Server Actions) · TypeScript · Tailwind CSS · Prisma · SQLite (or PostgreSQL) · Zod · bcrypt · jose (JWT session) · Recharts · Leaflet + OpenStreetMap.

### Using PostgreSQL (as the plan recommends)

1. `docker compose up -d` (uses the included `docker-compose.yml`)
2. In `prisma/schema.prisma`, change `provider = "sqlite"` to `"postgresql"`.
3. In `.env`, set `DATABASE_URL="postgresql://civic:civic@localhost:5432/civicconnect"`.
4. Delete `prisma/migrations`, then run `npx prisma migrate dev --name init` and `npm run db:seed`.

No other code changes are needed. Status and role fields are stored as validated strings, so the schema works on both databases.

## Complaint workflow

```
Submitted → Under Review → Assigned → In Progress → Resolved (awaiting verification) → Closed
              ↘ Needs Information ↗          ↖ returned for more work ↙        ↘ Reopened (citizen)
              ↘ Rejected (reason required)   employee may flag task → back to review
```

"Overdue" is a **flag** (target date passed and the complaint is not closed or rejected), not a separate status.

The only code path that changes a status is `transition()`. It checks the state machine for the actor's role, uses optimistic concurrency, records the old status, new status, actor, reason and time, and writes an audit entry.

## Requirements traceability

| Req. | Where it is implemented |
|---|---|
| FR-01 register/login/profile | `actions/auth.ts`, `/register`, `/login`, `/profile`, `/forgot-password` |
| FR-02 submit with evidence | `/citizen/complaints/new`, `submitComplaintAction` (up to 3 images, validated by content) |
| FR-03 unique tracking ref | `lib/tracking.ts` (CSPRNG, e.g. `CC-7KQ2-M9XD`, unique DB constraint) |
| FR-04 routing by category | `Category.departmentId` (managed in `/admin/categories`); copied to the complaint at submission |
| FR-05 review/accept/info/reject | Department panels in `complaints/[id]/panels.tsx`, `actions/department.ts` |
| FR-06 assign/reassign | `assignAction`: only active employees of the same department; history kept |
| FR-07 controlled status updates | `lib/workflow.ts` + `lib/complaint-service.ts` |
| FR-08 status & assignment history | `StatusHistory`, `Assignment` tables, shown in the timeline |
| FR-09 notifications | `lib/notify.ts`, `/notifications`, unread badge |
| FR-10 progress notes & evidence | Employee panels, `WorkUpdate` + `WORK_EVIDENCE` attachments |
| FR-11 citizen tracking | `/citizen/complaints`, complaint timeline, public `/track` |
| FR-12 feedback & reopening | One rating per closure cycle; reopening allowed within the configured window |
| FR-13 dashboards & reports | `/reports`, role dashboards, CSV export |
| FR-14 overdue detection | `lib/sla.ts` (overdue flag + automatic escalation sweep) |
| FR-15 audit log | `lib/audit.ts`, `/audit` |
| Advanced: SLA & escalation | Per-category target days × priority factor; escalated to the dept admin; monitors notified |
| Advanced: duplicate detection | `lib/duplicates.ts`; flags for staff review only, never auto-merges |
| Optional: AI-assisted classification | `lib/classifier.ts`: transparent keyword rules; the citizen confirms |

### Security and privacy (plan §12)

- **Authorisation on the server:** every page and Server Action calls `requireUser(roles)`, and record access goes through `rbac.ts`. If a user isn't allowed to see a complaint, they get a **404**, so they can't even tell it exists.
- **Passwords and sessions:** passwords are hashed with bcrypt. Sessions use a signed httpOnly SameSite cookie that expires after 8 hours. Role and active status are re-read on every request.
- **Input validation:** all input is validated with Zod, and database access is parameterised through Prisma.
- **File uploads:** files are type-checked by their bytes (JPEG/PNG/WebP only) and size-limited. They are stored outside `public/` and served only to users who are allowed to view the complaint.
- **Rate limits:** sign-in, registration, password reset and complaint submission are rate-limited.
- **Privacy:** public pages show only aggregate statistics. Citizens see staff **roles**, not staff names. Monitoring officers don't see citizen contact details. CSV exports contain no personal data.
- **Audit logging:** audit entries never include passwords or tokens.

### Reported metrics and their definitions

Every dashboard figure states how it is calculated (plan §10):

- **Resolution rate** = (resolved + closed) ÷ (received − rejected), for complaints submitted in the selected date range.
- **Average time to close** = mean of (verified closure − submission) over closed complaints.
- **Overdue** = past the target date and not closed or rejected. It counts complaints from any submission date.

## Known limitations of the prototype

- **Email is simulated.** Password-reset links are printed to the server console, and also shown on screen when `DEMO_SHOW_RESET_LINK=true`. In-app notifications are the main channel.
- **Single-instance design.** The rate limiter keeps its counts in memory. Uploaded files are stored on local disk; use object storage such as Cloudinary or S3 in a real deployment.
- **SLA checks run on page load.** The escalation check runs when a staff dashboard opens, or from **Run SLA check now**. A real deployment would also run it on a schedule.
- **Map tiles come from OpenStreetMap's servers.** If they are unreachable, the address text still works because it is the core location data.
