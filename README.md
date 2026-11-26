# Pir Pagara Sharif Heritage Portal: server-backed build

FastAPI + PostgreSQL + S3-compatible file storage (Cloudflare R2 / Backblaze B2 / AWS S3), with a no-build web interface.
Public site, six staff roles plus Editor, approval workflows, private student and ID records, complaint tracking, audit log.

> Independent portal. Do not present it as official until authorised. Seed data is fictional and marked DEMO.
> **Not production-ready until you have done your own security review and deployment verification** (see Known limitations).

## Run locally (SQLite, local files)
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python -m app.cli seed-demo            # fictional data; prints demo passwords ONCE
uvicorn app.main:app --reload          # http://localhost:8000  (API docs: /api/docs)
pytest                                 # 19 tests
```
For a real (empty) database instead of demo data: `ADMIN_PASSWORD='Your-Strong-Pass-1' python -m app.cli create-admin --username admin --email you@example.org`

## Deploy to Render
1. Push this folder to a GitHub repository.
2. Create a **Cloudflare R2** bucket (private) and an API token with read/write on it. Note the bucket name and the S3 endpoint `https://<account-id>.r2.cloudflarestorage.com`.
3. In Render choose **New > Blueprint** and select the repo. `render.yaml` creates a PostgreSQL database and a web service; fill the four `S3_*` values when prompted.
4. On every deploy `alembic upgrade head` runs automatically (preDeployCommand).
5. Open the service Shell once and create the first Super Admin: `ADMIN_PASSWORD='...' python -m app.cli create-admin --username admin --email you@example.org`
6. Log in, create a **second** Super Admin (admins cannot approve their own submissions), then create Areas, Khalifas, institutions and staff accounts from the dashboard.
7. Add your domain in Render (HTTPS is automatic). Confirm `COOKIE_SECURE=true`.
Free web services sleep and free databases expire; use paid plans for real records and check current prices at render.com/pricing and your storage provider before launch.

**Backups:** use Render's database backups (plan dependent) and also schedule `pg_dump "$DATABASE_URL" -Fc -f backup.dump`; restore with `pg_restore --clean --no-owner -d "$DATABASE_URL" backup.dump`. Enable versioning on the storage bucket. **Test a restore before storing real data.**

## Roles and scopes (enforced on the server in every request)
| Role | Can |
|---|---|
| Super Admin | everything: users, access requests, Khalifas/areas, review queue, all complaints, reports, audit log, IDs, transfers |
| Madrasa Admin | own institution: students, courses, IDs; registers new institutions for approval |
| Teacher | own institution: add/search/edit/deactivate students |
| Khalifa | only complaints assigned to them; submits own events for approval |
| Author / Media Manager / Editor | submit books+articles / audio+video / news+articles; see own feedback; cannot approve |
| Public | browse approved content; submit and track complaints with reference + secret |

Key rules: admins cannot approve their own submissions (`ALLOW_SELF_APPROVE=false`); complaints about a Khalifa go to the central desk and are never shown to that Khalifa; internal notes are never shown to complainants; a message never marks a complaint solved; only an admin can mark it Resolved, and only after a resolution was proposed.

## Layout
`app/` API (routers_*.py per area, models.py schema, deps.py auth/scope, security.py, storage.py) · `static/` web UI · `migrations/` Alembic · `tests/` · `render.yaml` · `.env.example`

## Specification coverage
Public pages and search, registration/access requests, six roles, institutions and verification (with retained approved version), students (private, aggregates unknown-vs-zero), courses, Khalifa registry and area directory, schedules with cancellation, library/audio/video/articles/news with approval, complaints (routing, tracking, reassignment, escalation, reopen, SLA/overdue, reports), ID registry with masking, central verification queue, audit log, uploads with content sniffing and safe storage keys, PostgreSQL schema with migrations.

## Known limitations (not done; be honest with users)
- **No MFA**, no self-service email password reset (Super Admin issues temporary passwords), no email notifications (in-dashboard only).
- **Uploads pass through the app** (default 200 MB cap). Very large video should move to direct-to-storage uploads or a streaming service. File type is verified by content sniffing; there is **no antivirus scan** or video transcoding.
- Rate limiting is in memory (per instance). Use a shared store or gateway if you run several instances. The client IP is read from `X-Forwarded-For`, which is only trustworthy behind Render's proxy.
- Complaint evidence attachments, Khalifa verification documents, teacher/enrollment tables (students link directly to an institution), per-student attendance and automated retention/deletion are **not implemented**.
- The web interface is English only (the earlier offline preview had Sindhi; the dictionary can be ported). No accessibility audit.
- Tested on SQLite and PostgreSQL 16 and with a mock S3; **not** tested on Render, real R2/B2, large files, load, or by an external security reviewer.
- Real historical text, institution lists, identities and licensed media require authorised source material before launch.
