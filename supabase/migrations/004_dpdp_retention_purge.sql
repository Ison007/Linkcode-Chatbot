-- 004_dpdp_retention_purge.sql
-- Automated DPDP Act 2023 & Rule 10 data-minimization purge:
--   • chat_logs & chat_sessions: deleted after 90 days
--   • leads: deleted after 365 days (1 year)
--   • booking_events: deleted after 365 days
-- Run weekly via infra/github_workflows/supabase_keepalive_and_purge.yml (or pg_cron if enabled).

create or replace function public.purge_expired_dpdp_data(
    chat_retention_days integer default 90,
    lead_retention_days integer default 365
)
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
    deleted_logs integer := 0;
    deleted_sessions integer := 0;
    deleted_leads integer := 0;
    deleted_bookings integer := 0;
begin
    delete from public.chat_logs
     where created_at < now() - make_interval(days => greatest(7, chat_retention_days));
    get diagnostics deleted_logs = row_count;

    delete from public.chat_sessions
     where last_active_at < now() - make_interval(days => greatest(7, chat_retention_days));
    get diagnostics deleted_sessions = row_count;

    delete from public.leads
     where created_at < now() - make_interval(days => greatest(30, lead_retention_days));
    get diagnostics deleted_leads = row_count;

    delete from public.booking_events
     where received_at < now() - make_interval(days => greatest(30, lead_retention_days));
    get diagnostics deleted_bookings = row_count;

    return jsonb_build_object(
        'purged_at', now(),
        'deleted_chat_logs', deleted_logs,
        'deleted_chat_sessions', deleted_sessions,
        'deleted_leads', deleted_leads,
        'deleted_booking_events', deleted_bookings
    );
end;
$$;

revoke execute on function public.purge_expired_dpdp_data(integer, integer) from public, anon, authenticated;
grant execute on function public.purge_expired_dpdp_data(integer, integer) to service_role;

-- Optional Supabase pg_cron schedule (uncomment if pg_cron extension is enabled):
-- select cron.schedule('linkcode_dpdp_purge', '0 3 * * 0', $$select public.purge_expired_dpdp_data(90, 365);$$);
