"""Shared Pydantic v2 input/output contracts for all 5 Linkcode MCP servers.

Matches data/training/schemas/sft_record.schema.json (action_hint enum and exact manifest.json card_id values).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ActionHint = Literal[
    "none",
    "book_demo",
    "contact_counselor",
    "whatsapp",
    "download_syllabus",
    "hire_from_us",
    "careers",
]

RetrievalSource = Literal["bm25", "vector", "hybrid_rrf"]


class CourseSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    card_id: str
    title: str
    duration: str | None = None
    learning_modes: str | None = None
    syllabus_pdf_url: str | None = None
    source_urls: list[str] = Field(default_factory=list)
    effective_date: str


class ListCoursesOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    handbook_version: str
    count: int
    courses: list[CourseSummary]


class SearchKnowledgeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(..., min_length=1, max_length=500)
    top_k: int = Field(default=5, ge=1, le=15)


class SearchHit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    card_id: str
    title: str
    section: str
    snippet: str
    score: float
    source_urls: list[str] = Field(default_factory=list)
    effective_date: str
    retrieval_source: RetrievalSource


class SearchKnowledgeOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str
    handbook_version: str
    mode: Literal["local_bm25", "hybrid_supabase_bm25"]
    results: list[SearchHit]
    abstain_hint: bool
    policy_notice: str | None = None


class CardDetailOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    found: bool
    card_id: str
    card_type: Literal["course", "policy", "flyer"] | None = None
    title: str | None = None
    content: str | None = None
    syllabus_pdf_url: str | None = None
    source_urls: list[str] = Field(default_factory=list)
    effective_date: str | None = None
    sha256: str | None = None
    error: str | None = None


class DemoSlot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_utc: str
    end_utc: str | None = None
    label: str
    booking_url: str | None = None


class DemoSlotsOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: Literal["calcom_live", "calcom_cache", "unconfigured", "calcom_error"]
    event_type_id: str | None = None
    booking_url: str | None = None
    slots: list[DemoSlot] = Field(default_factory=list)
    note: str | None = None


class OfficialBookingUrlOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    booking_url: str | None = None
    configured: bool
    whatsapp_urls: list[str] = Field(default_factory=list)
    phones: list[str] = Field(default_factory=list)
    email: str = "info@linkcode.in"


class CallbackLeadInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=2, max_length=120)
    phone: str = Field(..., min_length=10, max_length=25)
    email: str | None = Field(default=None, max_length=180)
    course_interest: str = Field(default="General Enquiry", min_length=2, max_length=120)
    preferred_mode: Literal["online", "offline", "undecided"] | None = "undecided"
    notes: str | None = Field(default=None, max_length=600)
    session_id: str | None = Field(default=None, max_length=120)
    age_18_plus: bool
    dpdp_consent: bool
    consent_version: str = Field(default="dpdp-v1.0", max_length=32)
    source_channel: str = Field(default="web_widget", max_length=40)


class CallbackLeadOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    accepted: bool
    reference_id: str | None = None
    storage_mode: Literal["supabase", "dry_run", "rejected"]
    message: str
    errors: list[str] = Field(default_factory=list)


class UnansweredTopicInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    topic_summary: str = Field(..., min_length=3, max_length=400)
    category: str = Field(default="missing_info", max_length=60)
    user_language: str = Field(default="en", max_length=20)
    top_bm25_score: float | None = None


class UnansweredTopicOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    logged: bool
    storage_mode: Literal["supabase", "dry_run", "rejected"]
    scrubbed_summary: str
    message: str


class FlaggedChatItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    created_at: str | None = None
    reason: str
    user_query_redacted: str
    abstained: bool = False
    cited_ids: list[str] = Field(default_factory=list)
    verifier_flags: list[str] = Field(default_factory=list)


class FlaggedChatsOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    authorized: bool
    source: Literal["supabase", "unconfigured", "error"]
    count: int = 0
    items: list[FlaggedChatItem] = Field(default_factory=list)
    message: str | None = None


class EvalScorecard(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str
    created_at: str | None = None
    metrics: dict[str, float | int | str] = Field(default_factory=dict)
    source_path: str | None = None


class EvalScorecardOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    authorized: bool
    source: Literal["supabase", "local_reports", "unconfigured", "error"]
    scorecards: list[EvalScorecard] = Field(default_factory=list)
    message: str | None = None


class ServiceProbe(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    status: Literal["ok", "degraded", "unconfigured", "error"]
    detail: str


class SystemHealthOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    authorized: bool
    overall_status: Literal["ok", "degraded", "error"]
    probes: list[ServiceProbe] = Field(default_factory=list)
    message: str | None = None


class RollbackOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    authorized: bool
    success: bool
    storage_mode: Literal["supabase", "dry_run", "rejected"]
    target_version: str
    previous_version: str | None = None
    message: str
