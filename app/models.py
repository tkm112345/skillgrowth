import uuid
from datetime import date, datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


class EvidenceEntry(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    # "certification" | "checkin" | "education" | "employment" | "project" | "learning_activity"
    source_type: str
    raw_input: str
    file_path: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class Skill(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    name: str
    category: str = "未分類"
    first_observed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    last_observed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    include_in_resume: bool = True
    # 1-5, user-set manually (not derived from activity — see Skills.vue and
    # the Concept page's "activity-based, not self-assessment" principle,
    # a deliberate exception made for this one field). None = not yet set.
    proficiency: Optional[int] = None


class SkillLink(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    evidence_id: str = Field(foreign_key="evidenceentry.id", index=True)
    skill_id: str = Field(foreign_key="skill.id", index=True)
    mention_text: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ExportSnapshot(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    content: str
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    edited_at: Optional[datetime] = None


class Settings(SQLModel, table=True):
    id: int = Field(default=1, primary_key=True)
    openai_base_url: str = "https://api.openai.com/v1"
    openai_api_key: str = ""
    # No hardcoded model name here on purpose — one picked today reads as
    # stale in a year regardless of which model it is. The Settings page's
    # input still shows "gpt-4o-mini" as a placeholder/example; an empty
    # value here just means the user hasn't chosen yet, and the existing
    # LLMRequestError -> 502 handling already surfaces the provider's own
    # "model is required" error clearly if they try to use it unconfigured.
    llm_model: str = ""
    llm_vision_model: str = ""
    skill_extraction_enabled: bool = False
    # Appended to CONSULT_SYSTEM_PROMPT (app/llm.py) for Career Consult only —
    # the other two AI features parse a strict JSON contract out of the
    # LLM's reply, so letting the user edit their prompts risks breaking
    # that parsing. Consult is free-form chat, so there's nothing to break.
    consult_custom_instructions: str = ""
    # Comma-separated ids of `consult_agents` extensions the user switched
    # off on the Settings page (see app/extensions.py). Empty = all enabled,
    # so an extension added later is on by default.
    disabled_extensions: str = ""


class CareerGoal(SQLModel, table=True):
    horizon: str = Field(primary_key=True)  # "this_year" | "5_years" | "10_years"
    description: str = ""
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    # Default False: this data was never shown on the resume before this
    # field existed, so an upgraded install must not start leaking it into
    # a generated resume without the user explicitly opting in per horizon.
    include_in_resume: bool = False


class CareerVision(SQLModel, table=True):
    id: int = Field(default=1, primary_key=True)  # singleton row, id=1
    content: str = ""
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    # Default False — same reasoning as CareerGoal.include_in_resume above.
    include_in_resume: bool = False


class PersonalValues(SQLModel, table=True):
    # Same shape as CareerVision — singleton row, id=1, no history. A
    # second deliberate exception to "activity-based, not self-assessment"
    # (the first is Skill.proficiency, see docs/ARCHITECTURE.md) — a
    # personal-values statement has no activity to derive it from by
    # definition. Default True (unlike CareerVision/CareerGoal): this is a
    # brand-new table with no existing data on any install, so there's no
    # "don't surprise upgraded installs" risk to guard against.
    id: int = Field(default=1, primary_key=True)
    content: str = ""
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    include_in_resume: bool = True


class CareerGoalHistory(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    horizon: str
    description: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ReflectionLog(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    note: str = ""


class Education(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    school: str
    degree: str = ""
    major: str = ""
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    achievements: str = ""
    evidence_id: Optional[str] = Field(default=None, foreign_key="evidenceentry.id", index=True)


class Employment(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    company: str
    department: str = ""
    role: str = ""
    start_date: Optional[date] = None
    end_date: Optional[date] = None  # null = 現職
    evidence_id: Optional[str] = Field(default=None, foreign_key="evidenceentry.id", index=True)


class Project(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    employment_id: Optional[str] = Field(default=None, foreign_key="employment.id", index=True)
    title: str
    role: str = ""
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    description: str = ""
    evidence_id: Optional[str] = Field(default=None, foreign_key="evidenceentry.id", index=True)


class ExternalLink(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    label: str  # e.g. "GitHub", "X", "note", "Zenn", "Blog" — free text, not a fixed enum
    url: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    # Default False — same "don't surprise an upgraded install" reasoning as
    # CareerGoal/CareerVision.include_in_resume: this link was never on the
    # resume before this field existed.
    include_in_resume: bool = False


class PortfolioItem(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    title: str
    description: str = ""  # free text, deliberately not run through skill extraction
    # nullable FK to Project; must be a standalone project (employment_id IS NULL),
    # enforced in app/routers/portfolio.py, not at the schema level
    project_id: Optional[str] = Field(default=None, foreign_key="project.id", index=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    # Default False — same reasoning as ExternalLink.include_in_resume above.
    include_in_resume: bool = False


class PortfolioLink(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    portfolio_item_id: str = Field(foreign_key="portfolioitem.id", index=True)
    label: str
    url: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class PortfolioFile(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    portfolio_item_id: str = Field(foreign_key="portfolioitem.id", index=True)
    original_filename: str
    file_path: str
    content_type: str = ""
    size_bytes: int = 0
    uploaded_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class LearningActivity(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    # Free text matching an ActivityType.label at the time of creation (see
    # below) — not a foreign key, so renaming/deleting a type never touches
    # past entries. "certification" is the one reserved value: it drives the
    # resume's Certifications section (app/resume_builder.py) and the
    # certificate-image upload field (frontend Timeline.vue).
    activity_type: str
    title: str
    activity_date: Optional[date] = None
    # Only meaningful for activity_type == "certification" — an optional
    # expiration date shown on the certifications list page.
    expiry_date: Optional[date] = None
    notes: str = ""
    evidence_id: Optional[str] = Field(default=None, foreign_key="evidenceentry.id", index=True)
    # For activity_type == "certification", controls whether
    # resume_builder.py's Certifications section includes this entry (the
    # same role Skill.include_in_resume plays for skills). For any other
    # type, this is the row-level fine exclusion on top of
    # ActivityType.include_in_resume's type-level gate (see that field) —
    # it only has an effect once the type itself is opted in.
    include_in_resume: bool = True


class ActivityType(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    label: str
    is_protected: bool = False
    # Which learning.type* i18n key to display instead of `label` verbatim,
    # for the seeded defaults. Cleared on rename, since a user-edited label
    # is free text from then on, not a translated default.
    translation_key: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    # Type-level gate for the resume's "Activities & Links" section: a
    # LearningActivity of this type is only eligible to appear there when
    # this is True (default False — opt-in, same reasoning as every other
    # new resume-visible field added alongside this one). "certification"
    # is deliberately never gated by this — it already has its own
    # Certifications section and is excluded from this section's query
    # regardless of this flag. The per-row LearningActivity.include_in_resume
    # still applies on top of this, for hiding one entry of an otherwise
    # resume-visible type.
    include_in_resume: bool = False


class SelfFeedback(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    entry_date: date
    accomplishments: str = ""  # やったこと
    reflection: str = ""  # 所感・反省
    next_steps: str = ""  # 次に活かすこと
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SelfPR(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    content: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    is_selected: bool = False


class ConsultSession(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    title: str = ""
    # Optional, set only at creation — the industry this consultation should
    # specialize its advice for. Per-session rather than a Settings-wide
    # default, so different conversations can target different industries.
    target_industry: Optional[str] = None
    # Career Consult persona from a `consult_agents` extension (see
    # app/extensions.py). None, or an id no longer installed, means the
    # built-in persona in app/llm.py.
    agent_id: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ConsultMessage(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    session_id: str = Field(foreign_key="consultsession.id", index=True)
    role: str  # "user" | "assistant"
    content: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ResumeTemplate(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    name: str
    file_path: str
    section_formats: str = "{}"  # JSON text, e.g. {"employment": "table", "projects": "bullet"}
    is_selected: bool = False
    uploaded_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ResumeMdTemplate(SQLModel, table=True):
    # Same shape as ResumeTemplate, kept as its own table rather than a
    # shared one with a format discriminator — select_only() clears every
    # other row of a model when marking one selected, so a docx template
    # and a Markdown template must live in separate tables to have
    # independent "exactly one selected" invariants (mirrors how
    # RirekishoTemplate is kept separate from ResumeTemplate despite the
    # near-identical shape).
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    name: str
    file_path: str
    section_formats: str = "{}"  # JSON text, e.g. {"employment": "table", "projects": "bullet"}
    is_selected: bool = False
    uploaded_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class PersonalInfo(SQLModel, table=True):
    # Singleton row, id=1 — same shape as CareerVision/Settings. Only the
    # static personal facts a rirekisho needs (name, contact, address,
    # photo). Deliberately excludes gender, dependents, commute time, the
    # "requests" column, and motivation for applying — those are either
    # sensitive with little value in a portable career record, or vary per
    # application, so they're left for the uploaded template to leave blank
    # for hand-filling instead.
    id: int = Field(default=1, primary_key=True)
    name: str = ""
    name_kana: str = ""
    birthdate: Optional[date] = None
    postal_code: str = ""
    address: str = ""
    address_kana: str = ""
    phone: str = ""
    email: str = ""
    photo_path: Optional[str] = None
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class RirekishoTemplate(SQLModel, table=True):
    # Same shape as ResumeTemplate, minus section_formats — a rirekisho's
    # tag set (see app/rirekisho_docx.py) has no user-configurable
    # bullet/table choice.
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    name: str
    file_path: str
    is_selected: bool = False
    uploaded_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SampleDataRecord(SQLModel, table=True):
    """Tracks exactly which rows a `load-sample` call created, so
    `reset-sample` can remove precisely those rows (and only those) even if
    load-sample has been run more than once or the user has since added
    their own real data alongside it."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    table_name: str
    record_id: str  # the row's real id, or a CareerGoal horizon


class PlannedCertification(SQLModel, table=True):
    # A certification the user is considering or has scheduled to take —
    # deliberately separate from LearningActivity, which only models
    # already-earned certifications (resume_builder.py, the certification
    # graph node, and the Activity feed's certification filter all assume
    # that). "status" is checked against PLANNED_CERTIFICATION_STATUSES in
    # app/routers/planned_certifications.py, not at the schema level (same
    # pattern as CareerGoal.horizon).
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    title: str
    status: str  # "considering" | "planned"
    target_date: Optional[date] = None
    notes: str = ""
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class Bookmark(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    url: str
    title: str
    memo: str = ""
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
