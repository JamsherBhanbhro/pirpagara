# Test report

Date: 2026-11-26. Automated: `pytest` (22 tests, section 10 of the specification) plus a Chromium end-to-end smoke test.

## Environments
| Environment | Result |
|---|---|
| SQLite, schema from models | 22 passed |
| **PostgreSQL 16.2**, schema from `alembic upgrade head` | 22 passed |
| Chromium against a running uvicorn server (demo data) | pass: all public pages, complaint form + receipt + tracking, Khalifa login + acknowledge, all Super Admin tabs, no browser console errors |

## Tests
| Test | Result |
|---|---|
| test_public_endpoints_open_without_login | PASS |
| test_login_csrf_lockout_and_access_requests | PASS |
| test_password_change_suspend_and_admin_only | PASS |
| test_forbidden_cross_institution_access | PASS |
| test_new_madrasa_registration_approval_and_pending_edit | PASS |
| test_admin_cannot_self_approve | PASS |
| test_teacher_adds_student_and_public_aggregate_updates | PASS |
| test_id_upload_and_search_restricted | PASS |
| test_upload_validation | PASS |
| test_author_uploads_book_approval_enables_public_download | PASS |
| test_submit_requires_rights_and_review_feedback_loop | PASS |
| test_audio_video_upload_approval_and_playback | PASS |
| test_schedule_approval_and_cancellation | PASS |
| test_news_and_article_publishing | PASS |
| test_complaint_full_lifecycle | PASS |
| test_complaint_about_khalifa_goes_to_central_desk | PASS |
| test_complaint_validation_and_rate_limit | PASS |
| test_complaint_reports_are_aggregate_only | PASS |
| test_s3_put_and_presigned_download | PASS |
| test_purge_demo_removes_everything_once_then_does_nothing | PASS |
| test_ensure_admin_rules | PASS |
| test_khalifa_added_by_admin_appears_in_public_dropdown_and_phone_numbers | PASS |

## What the tests prove
Also: the first-start routine (create your own Super Admin from environment settings; remove demo data once and never again), a Khalifa added by the Super Admin appearing automatically in the public dropdown, phone numbers for users and Khalifas, and the upgrade of an existing database from the first migration to the second. Browser check (Chromium, English and Sindhi): purge, admin login, adding an area and a Khalifa, the Khalifa dropdown in the complaint and user forms, saving a phone number, submitting a complaint with the Sindhi interface on, no console errors.

Public navigation and unpublished-content hiding; login, CSRF, lockout, session revocation; access requests that never grant a role; forbidden cross-institution access; institution registration, approval, pending-edit rule and self-approval block; teacher adds student and the public aggregate changes (unknown vs zero); ID upload/search limited to authorised staff with masking; upload type/size validation; book upload, approval, public reading and download; audio/video approval and seekable playback; schedule approval and cancellation; news and article publishing; the complete complaint lifecycle including reassignment, escalation, reopening, complaints about a Khalifa routed to the central desk, privacy of the public tracking view, rate limiting and aggregate-only reports.

## Not tested / known limitations
- Not deployed to Render. The S3 code path passes against an in-process mock S3 (moto) but has not been run against real Cloudflare R2 or Backblaze B2.
- No load testing, no penetration test, no accessibility audit, no antivirus scanning of uploads.
- Tested with small fake files; large video uploads are not exercised.
- See README "Known limitations".

## Flakiness note
One PostgreSQL run (immediately after the final packaging edits) reported 1 failed / 18 passed. The failing test was not captured. It was not reproducible in 6 further SQLite runs and 4 further PostgreSQL runs (all 22 passed), but it was not diagnosed, so treat the suite as passing with one unexplained intermittent failure. Run `pytest` in your own environment before relying on it.
