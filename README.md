# Dargah Sharif Heritage Portal: server-backed build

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
pytest                                 # 22 tests
```
For a real (empty) database instead of demo data: `ADMIN_PASSWORD='Your-Strong-Pass-1' python -m app.cli create-admin --username admin --email you@example.org`

## Deploy to Render
**Free test (no real data):** the included `render.yaml` uses free plans. In Render choose New > Blueprint, pick your repository, then open the web service > Environment and set `ADMIN_USERNAME`, `ADMIN_EMAIL` and `ADMIN_PASSWORD` (10+ characters, upper-case letters and digits). On every start the service runs `alembic upgrade head`, then `python -m app.cli startup`, which creates **your** Super Admin if no real admin exists. There are no demo accounts and no demo records.
Free web services sleep, free databases expire after 30 days and uploaded files are lost on restart, so use it for testing only.

**Real use:** rename `render.paid.yaml` to `render.yaml` (paid web service and database), create a private **Cloudflare R2** bucket, fill the `S3_*` values and the `ADMIN_*` values, and add your domain. Check current prices first.

**Removing earlier demo data:** if your database still contains the DEMO accounts and records, set `PURGE_DEMO=true` once and restart. While demo accounts exist this **deletes everything in the database**, then your admin is created. Afterwards it does nothing, so it is safe if you forget to remove the setting. Remove the setting anyway.

After the first login: create a second Super Admin (admins cannot approve their own submissions), then use the dashboard **Khalifas** tab to add areas and Khalifas. They appear automatically in the complaint form, the Khalifa directory and the user and institution dropdowns.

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
`tools_i18n/` Sindhi phrase list and builder · `app/` API (routers_*.py per area, models.py schema, deps.py auth/scope, security.py, storage.py) · `static/` web UI · `migrations/` Alembic · `tests/` · `render.yaml` · `.env.example`

## Specification coverage
Public pages and search, registration/access requests, six roles, institutions and verification (with retained approved version), students (private, aggregates unknown-vs-zero), courses, Khalifa registry and area directory, schedules with cancellation, library/audio/video/articles/news with approval, complaints (routing, tracking, reassignment, escalation, reopen, SLA/overdue, reports), ID registry with masking, central verification queue, audit log, uploads with content sniffing and safe storage keys, PostgreSQL schema with migrations.

## Known limitations (not done; be honest with users)
- **No MFA**, no self-service email password reset (Super Admin issues temporary passwords), no email notifications (in-dashboard only).
- **Uploads pass through the app** (default 200 MB cap). Very large video should move to direct-to-storage uploads or a streaming service. File type is verified by content sniffing; there is **no antivirus scan** or video transcoding.
- Rate limiting is in memory (per instance). Use a shared store or gateway if you run several instances. The client IP is read from `X-Forwarded-For`, which is only trustworthy behind Render's proxy.
- Complaint evidence attachments, Khalifa verification documents, teacher/enrollment tables (students link directly to an institution), per-student attendance and automated retention/deletion are **not implemented**.
- The interface switches between **English and Sindhi** (button in the header; right-to-left layout). Fixed interface text is translated; names, titles and descriptions that people enter stay as typed. The Sindhi wording was written by an AI assistant and **needs review by a native speaker** (edit `tools_i18n/new.json` and `tools_i18n/base_sd.js`, then run `python tools_i18n/build_i18n.py`). No accessibility audit.
- The cover illustration (`static/img/hero.svg`) is original artwork, not a photograph. Replace it with licensed photographs if you have them.
- Tested on SQLite and PostgreSQL 16 and with a mock S3; **not** tested on Render, real R2/B2, large files, load, or by an external security reviewer.
- Real historical text, institution lists, identities and licensed media require authorised source material before launch.
