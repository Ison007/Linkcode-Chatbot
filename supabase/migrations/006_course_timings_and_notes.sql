-- 006_course_timings_and_notes.sql
-- Adds structured batch timing & admin notes fields for 1-click Admin UI course/batch management.
-- Safe to run on both fresh and already-migrated Supabase databases.

alter table public.courses
    add column if not exists batch_timings text,
    add column if not exists admin_notes text,
    add column if not exists updated_by text default 'seed';

-- Refresh active_courses_view so public read-only catalog reflects approved batch timings.
create or replace view public.active_courses_view as
select
    course_id,
    card_id,
    title,
    duration_text,
    learning_modes,
    batch_timings,
    next_batch_date,
    approved_fee_inr,
    source_url,
    syllabus_pdf_url
from public.courses
where is_active = true
order by title asc;

grant select on public.active_courses_view to anon, authenticated, service_role;
