-- 003_rls_policies.sql
-- Strict Row-Level Security padlock.
-- Even if the Supabase anon key is visible in browser tools, visitors CANNOT read/write leads, chat logs, or staging tables.

alter table public.courses enable row level security;
alter table public.handbook_versions enable row level security;
alter table public.knowledge_chunks enable row level security;
alter table public.chat_sessions enable row level security;
alter table public.chat_logs enable row level security;
alter table public.leads enable row level security;
alter table public.unanswered_topics enable row level security;
alter table public.booking_events enable row level security;
alter table public.daily_counters enable row level security;

-- Revoke broad public writes explicitly
revoke all on public.leads from anon, authenticated;
revoke all on public.chat_logs from anon, authenticated;
revoke all on public.chat_sessions from anon, authenticated;
revoke all on public.unanswered_topics from anon, authenticated;
revoke all on public.booking_events from anon, authenticated;
revoke all on public.daily_counters from anon, authenticated;
revoke all on public.knowledge_chunks from anon, authenticated;
revoke all on public.handbook_versions from anon, authenticated;

-- Allow read-only access to active course catalog only
drop policy if exists courses_public_read on public.courses;
create policy courses_public_read
    on public.courses
    for select
    to anon, authenticated
    using (is_active = true);

-- Restrict privileged RPCs to service_role only (never anon!)
revoke execute on function public.promote_handbook_version(text) from public, anon, authenticated;
revoke execute on function public.rollback_handbook_version(text) from public, anon, authenticated;
revoke execute on function public.match_active_chunks(vector, integer, float) from public, anon, authenticated;
grant execute on function public.match_active_chunks(vector, integer, float) to service_role;
grant execute on function public.promote_handbook_version(text) to service_role;
grant execute on function public.rollback_handbook_version(text) to service_role;
grant select on public.active_courses_view to anon, authenticated, service_role;
