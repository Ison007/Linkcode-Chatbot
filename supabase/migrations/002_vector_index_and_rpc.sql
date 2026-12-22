-- 002_vector_index_and_rpc.sql
-- HNSW cosine index for BGE-M3 (1024-dim) + active-only retrieval RPC + atomic handbook swap/rollback.

create index if not exists idx_knowledge_chunks_embedding_hnsw
    on public.knowledge_chunks
    using hnsw (embedding vector_cosine_ops)
    with (m = 16, ef_construction = 64);

-- Retrieve ONLY chunks from the single active handbook version that are approved and within validity window.
create or replace function public.match_active_chunks(
    query_embedding vector(1024),
    match_count integer default 15,
    min_similarity float default 0.15
)
returns table (
    id bigint,
    chunk_uid text,
    version_id text,
    card_id text,
    title text,
    section text,
    content text,
    source_urls text[],
    metadata jsonb,
    similarity float
)
language sql
stable
security definer
set search_path = public
as $$
    select
        kc.id,
        kc.chunk_uid,
        kc.version_id,
        kc.card_id,
        kc.title,
        kc.section,
        kc.content,
        kc.source_urls,
        kc.metadata,
        1 - (kc.embedding <=> query_embedding) as similarity
    from public.knowledge_chunks kc
    join public.handbook_versions hv on hv.version_id = kc.version_id
    where hv.is_active = true
      and kc.approved = true
      and kc.embedding is not null
      and kc.effective_from <= now()
      and (kc.expires_at is null or kc.expires_at > now())
      and (1 - (kc.embedding <=> query_embedding)) >= min_similarity
    order by kc.embedding <=> query_embedding asc
    limit greatest(1, least(match_count, 50));
$$;

-- Atomic handbook promotion: flips active version inside one transaction (zero partial brochure state).
create or replace function public.promote_handbook_version(target_version_id text)
returns void
language plpgsql
security definer
set search_path = public
as $$
begin
    if not exists (select 1 from public.handbook_versions where version_id = target_version_id) then
        raise exception 'Handbook version % does not exist', target_version_id;
    end if;

    update public.handbook_versions
       set is_active = false
     where is_active = true
       and version_id <> target_version_id;

    update public.handbook_versions
       set is_active = true,
           promoted_at = now()
     where version_id = target_version_id;
end;
$$;

-- 1-click rollback helper: switches back to the most recent previously promoted version (or an explicit one).
create or replace function public.rollback_handbook_version(target_version_id text default null)
returns text
language plpgsql
security definer
set search_path = public
as $$
declare
    chosen text;
begin
    if target_version_id is not null then
        chosen := target_version_id;
    else
        select version_id into chosen
          from public.handbook_versions
         where is_active = false
           and promoted_at is not null
         order by promoted_at desc
         limit 1;
    end if;

    if chosen is null then
        raise exception 'No previous handbook version available for rollback';
    end if;

    perform public.promote_handbook_version(chosen);
    return chosen;
end;
$$;

-- Public read-only view exposing active catalog metadata without raw internal tables.
create or replace view public.active_courses_view as
select
    course_id,
    card_id,
    title,
    duration_text,
    learning_modes,
    source_url,
    syllabus_pdf_url
from public.courses
where is_active = true
order by title asc;
