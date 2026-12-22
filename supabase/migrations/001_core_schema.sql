-- 001_core_schema.sql
-- Core schema for Linkcode-LLM Chatbot (Supabase Free + pgvector 1024-dim for BGE-M3).
-- Exact tables referenced by 002_vector_index_and_rpc.sql, 003_rls_policies.sql,
-- 004_dpdp_retention_purge.sql, seed_courses_v1.sql, and backend/app/rag/ingestor.py.

create extension if not exists pgcrypto;
create extension if not exists vector;

create table if not exists public.courses (
    course_id         text primary key,
    card_id           text unique not null,
    title             text not null,
    duration_text     text,
    learning_modes    text,
    source_url        text not null,
    syllabus_pdf_url  text,
    approved_fee_inr  numeric(12, 2),
    next_batch_date   date,
    is_active         boolean not null default true,
    updated_at        timestamptz not null default now()
);

create table if not exists public.handbook_versions (
    version_id        text primary key,
    description       text not null default '',
    manifest_sha256   text not null,
    card_count        integer not null default 0,
    is_active         boolean not null default false,
    created_at        timestamptz not null default now(),
    promoted_at       timestamptz
);

create unique index if not exists idx_handbook_single_active
    on public.handbook_versions (is_active)
    where is_active = true;

create table if not exists public.knowledge_chunks (
    id                bigserial primary key,
    chunk_uid         text unique not null,
    version_id        text not null references public.handbook_versions(version_id) on delete cascade,
    card_id           text not null,
    title             text not null,
    section           text not null,
    content           text not null,
    source_urls       text[] not null default '{}'::text[],
    content_sha256    text not null,
    embedding         vector(1024),
    approved          boolean not null default false,
    effective_from    timestamptz not null default now(),
    expires_at        timestamptz,
    metadata          jsonb not null default '{}'::jsonb,
    created_at        timestamptz not null default now()
);

create index if not exists idx_knowledge_chunks_version_card
    on public.knowledge_chunks (version_id, card_id);

create index if not exists idx_knowledge_chunks_active_window
    on public.knowledge_chunks (version_id, approved, effective_from, expires_at);

create table if not exists public.chat_sessions (
    session_id        text primary key,
    visitor_ip_hash   text,
    user_agent_hash   text,
    turn_count        integer not null default 0,
    created_at        timestamptz not null default now(),
    last_active_at    timestamptz not null default now()
);

create table if not exists public.chat_logs (
    id                bigserial primary key,
    session_id        text not null references public.chat_sessions(session_id) on delete cascade,
    query_redacted    text not null,
    reply_text        text not null,
    cited_ids         text[] not null default '{}'::text[],
    abstain           boolean not null default false,
    action_hint       text not null default 'none',
    retrieval_mode    text not null default 'bm25_local',
    guardrail_stage   text not null default 'ok',
    verifier_flags    text[] not null default '{}'::text[],
    latency_ms        integer,
    created_at        timestamptz not null default now()
);

create index if not exists idx_chat_logs_created_at
    on public.chat_logs (created_at desc);

create index if not exists idx_chat_logs_session
    on public.chat_logs (session_id, created_at desc);

-- DPDP Act 2023 compliant leads: separate unbundled consent_privacy & confirmed_18_plus
create table if not exists public.leads (
    lead_id           uuid primary key default gen_random_uuid(),
    session_id        text,
    full_name         text not null,
    phone_e164        text not null check (phone_e164 ~ '^\+91[6-9][0-9]{9}$'),
    email             text,
    interested_course text,
    preferred_mode    text check (preferred_mode is null or preferred_mode in ('online', 'offline', 'undecided')),
    note              text,
    consent_privacy   boolean not null check (consent_privacy = true),
    confirmed_18_plus boolean not null check (confirmed_18_plus = true),
    consent_version   text not null default 'dpdp-v1.0',
    consent_timestamp timestamptz not null default now(),
    source_channel    text not null default 'web_widget',
    status            text not null default 'NEW' check (status in ('NEW', 'CONTACTED', 'DEMO_BOOKED', 'ENROLLED', 'WITHDRAWN')),
    created_at        timestamptz not null default now()
);

create index if not exists idx_leads_created_at
    on public.leads (created_at desc);

create table if not exists public.unanswered_topics (
    id                bigserial primary key,
    query_redacted    text not null,
    reason            text not null,
    top_bm25_score    double precision,
    hit_count         integer not null default 1,
    first_seen_at     timestamptz not null default now(),
    last_seen_at      timestamptz not null default now()
);

create table if not exists public.booking_events (
    id                bigserial primary key,
    provider          text not null default 'calcom',
    event_uid         text unique not null,
    trigger_event     text not null,
    attendee_email    text,
    scheduled_at      timestamptz,
    raw_payload       jsonb not null default '{}'::jsonb,
    signature_valid   boolean not null default false,
    received_at       timestamptz not null default now()
);

create table if not exists public.daily_counters (
    day               date primary key,
    total_chats       integer not null default 0,
    abstentions       integer not null default 0,
    blocked_queries   integer not null default 0,
    verifier_blocks   integer not null default 0,
    leads_captured    integer not null default 0,
    bookings_received integer not null default 0,
    updated_at        timestamptz not null default now()
);
