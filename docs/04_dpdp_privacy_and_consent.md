# 04 — DPDP Act 2023 Privacy & Consent Controls

- **Unbundled Affirmative Consent:** `POST /api/leads` rejects requests unless both `consent_privacy=true` and `confirmed_18_plus=true` are explicitly submitted.
- **Age Gate:** Under-18 visitors are instructed to ask a parent or guardian to call LinkCode directly.
- **No SMS OTP:** Avoids TRAI DLT registration cost and toll-fraud risk; uses Resend Free email alerts to counselors.
- **PII Scrubbing:** Visitor emails (outside `@linkcode.in`) and non-official phone numbers are redacted before chat logging.
- **Retention & Automated Purge:** `supabase/migrations/004_dpdp_retention_purge.sql` deletes `chat_logs`/`chat_sessions` after 90 days and `leads`/`booking_events` after 365 days, triggered by `infra/github_workflows/supabase_keepalive_and_purge.yml`.
- **Database Isolation:** `supabase/migrations/003_rls_policies.sql` enables strict RLS on all tables and revokes `anon`/`authenticated` access to leads, chat logs, and vision staging tables.
