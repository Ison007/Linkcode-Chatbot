-- 005_vision_staging_tables.sql
-- Mode 2 Vision Ingestion staging queue, consensus conflict flags, and model eval scorecard history.
-- Strictly inaccessible to anon/public roles — touched ONLY by admin-authenticated linkcode_vision_ingest_mcp & admin routes.

create table if not exists public.staged_vision_extractions (
    extraction_id       uuid primary key default gen_random_uuid(),
    source_filename     text not null,
    file_sha256         text unique not null,
    mime_type           text not null,
    card_id_suggestion  text not null,
    paddle_ocr_json     jsonb not null default '{}'::jsonb,
    docling_json        jsonb not null default '{}'::jsonb,
    vlm_structured_json jsonb not null default '{}'::jsonb,
    proposed_markdown   text not null default '',
    consensus_status    text not null check (consensus_status in ('GREEN', 'YELLOW', 'RED')),
    review_state        text not null default 'PENDING' check (review_state in ('PENDING', 'APPROVED', 'REJECTED')),
    effective_from      date,
    expires_at          date,
    draft_qa_count      integer not null default 0,
    reviewer_note       text,
    created_at          timestamptz not null default now(),
    reviewed_at         timestamptz
);

create table if not exists public.conflict_flags (
    id                  bigserial primary key,
    extraction_id       uuid not null references public.staged_vision_extractions(extraction_id) on delete cascade,
    severity            text not null check (severity in ('YELLOW', 'RED')),
    code                text not null,
    message             text not null,
    paddle_value        text,
    vlm_value           text,
    catalog_value       text,
    resolved            boolean not null default false,
    created_at          timestamptz not null default now()
);

create index if not exists idx_conflict_flags_extraction
    on public.conflict_flags (extraction_id, resolved);

create table if not exists public.eval_runs (
    id                  bigserial primary key,
    model_version       text not null,
    dataset_version     text not null,
    eval_suite          text not null default 'locked_100q',
    recall_at_5         double precision,
    mrr                 double precision,
    faithfulness        double precision,
    abstention_acc      double precision,
    verifier_pass_rate  double precision,
    latency_p50_ms      integer,
    latency_p95_ms      integer,
    promoted            boolean not null default false,
    report_json         jsonb not null default '{}'::jsonb,
    created_at          timestamptz not null default now()
);

alter table public.staged_vision_extractions enable row level security;
alter table public.conflict_flags enable row level security;
alter table public.eval_runs enable row level security;

revoke all on public.staged_vision_extractions from anon, authenticated;
revoke all on public.conflict_flags from anon, authenticated;
revoke all on public.eval_runs from anon, authenticated;
