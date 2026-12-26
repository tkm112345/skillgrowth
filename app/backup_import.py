import base64
import os.path
import uuid
from datetime import date, datetime
from pathlib import Path

from sqlmodel import Session

from app import services
from app.db import (
    PERSONAL_INFO_DIR,
    PORTFOLIO_DIR,
    RESUME_MD_TEMPLATE_DIR,
    RESUME_TEMPLATE_DIR,
    RIREKISHO_TEMPLATE_DIR,
)
from app.models import (
    ActivityType,
    Bookmark,
    CareerGoal,
    CareerGoalHistory,
    CareerVision,
    ConsultMessage,
    ConsultSession,
    Education,
    Employment,
    EvidenceEntry,
    ExportSnapshot,
    ExternalLink,
    LearningActivity,
    PersonalInfo,
    PersonalValues,
    PlannedCertification,
    PortfolioFile,
    PortfolioItem,
    PortfolioLink,
    Project,
    ReflectionLog,
    ResumeMdTemplate,
    ResumeTemplate,
    RirekishoTemplate,
    SelfFeedback,
    SelfPR,
    Skill,
    SkillLink,
)
from app.routers.goals import HORIZONS


def _dt(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def _d(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def import_backup(session: Session, data: dict, track: dict[str, list[str]] | None = None) -> dict:
    """Restore (or seed) records from a backup-shaped dict.

    Every record gets a freshly generated id, and foreign keys (evidence_id,
    skill_id, employment_id) are remapped from the old ids in `data` to the
    new ones, since re-running an import must never collide with existing
    rows. CareerGoal is keyed by horizon (not id) and CareerVision/
    PersonalValues are singletons (id=1); all three only fill in a value
    that's still empty, so importing never silently overwrites a goal,
    vision, or values statement the user has already written.

    If `track` is given, the real id of every row this call creates (or, for
    CareerGoal, the horizon it filled in, or "1" for CareerVision) is
    appended under a table-name key — used by the sample-data loader so a
    later reset can remove exactly what it added, and nothing else.
    """

    def note(table: str, record_id: str) -> None:
        if track is not None:
            track.setdefault(table, []).append(record_id)

    counts: dict[str, int] = {}

    evidence_id_map: dict[str, str] = {}
    for row in data.get("evidence", []):
        entry = EvidenceEntry(
            source_type=row["source_type"],
            raw_input=row["raw_input"],
            file_path=row.get("file_path"),
            created_at=_dt(row["created_at"]),
        )
        session.add(entry)
        session.flush()
        evidence_id_map[row["id"]] = entry.id
        note("evidence", entry.id)
    counts["evidence"] = len(evidence_id_map)

    skill_id_map: dict[str, str] = {}
    for row in data.get("skills", []):
        skill = Skill(
            name=row["name"],
            category=row["category"],
            first_observed_at=_dt(row["first_observed_at"]),
            last_observed_at=_dt(row["last_observed_at"]),
            include_in_resume=row.get("include_in_resume", True),
        )
        session.add(skill)
        session.flush()
        skill_id_map[row["id"]] = skill.id
        note("skill", skill.id)
    counts["skills"] = len(skill_id_map)

    counts["skill_links"] = 0
    for row in data.get("skill_links", []):
        ev_id = evidence_id_map.get(row["evidence_id"])
        sk_id = skill_id_map.get(row["skill_id"])
        if not ev_id or not sk_id:
            continue
        link = SkillLink(
            evidence_id=ev_id,
            skill_id=sk_id,
            mention_text=row["mention_text"],
            created_at=_dt(row["created_at"]),
        )
        session.add(link)
        session.flush()
        note("skill_link", link.id)
        counts["skill_links"] += 1

    employment_id_map: dict[str, str] = {}
    for row in data.get("employment", []):
        emp = Employment(
            company=row["company"],
            department=row.get("department", ""),
            role=row.get("role", ""),
            start_date=_d(row.get("start_date")),
            end_date=_d(row.get("end_date")),
            evidence_id=evidence_id_map.get(row.get("evidence_id")),
        )
        session.add(emp)
        session.flush()
        employment_id_map[row["id"]] = emp.id
        note("employment", emp.id)
    counts["employment"] = len(employment_id_map)

    counts["education"] = 0
    for row in data.get("education", []):
        edu = Education(
            school=row["school"],
            degree=row.get("degree", ""),
            major=row.get("major", ""),
            start_date=_d(row.get("start_date")),
            end_date=_d(row.get("end_date")),
            achievements=row.get("achievements", ""),
            evidence_id=evidence_id_map.get(row.get("evidence_id")),
        )
        session.add(edu)
        session.flush()
        note("education", edu.id)
        counts["education"] += 1

    project_id_map: dict[str, str] = {}
    for row in data.get("projects", []):
        project = Project(
            employment_id=employment_id_map.get(row.get("employment_id")),
            title=row["title"],
            role=row.get("role", ""),
            start_date=_d(row.get("start_date")),
            end_date=_d(row.get("end_date")),
            description=row.get("description", ""),
            evidence_id=evidence_id_map.get(row.get("evidence_id")),
        )
        session.add(project)
        session.flush()
        project_id_map[row["id"]] = project.id
        note("project", project.id)
    counts["projects"] = len(project_id_map)

    # Deduped by label (case-insensitive), not always-inserted like most
    # tables above: unlike everything else here, the 5 default types already
    # exist on any normally-initialized install (seeded by app.db.init_db),
    # so an unconditional insert would double them on every restore.
    # is_protected/translation_key are never taken from backup data — those
    # are this app's own invariants, not something a backup should be able
    # to grant or revoke.
    counts["activity_types"] = 0
    for row in data.get("activity_types", []):
        label = (row.get("label") or "").strip()
        if not label:
            continue
        existing = services.find_activity_type_by_label(session, label)
        if existing:
            continue
        activity_type = ActivityType(label=label, include_in_resume=row.get("include_in_resume", False))
        session.add(activity_type)
        session.flush()
        note("activity_type", activity_type.id)
        counts["activity_types"] += 1

    counts["learning_activities"] = 0
    for row in data.get("learning_activities", []):
        activity = LearningActivity(
            activity_type=row["activity_type"],
            title=row["title"],
            activity_date=_d(row.get("activity_date")),
            notes=row.get("notes", ""),
            evidence_id=evidence_id_map.get(row.get("evidence_id")),
        )
        session.add(activity)
        session.flush()
        note("learning_activity", activity.id)
        counts["learning_activities"] += 1

    counts["planned_certifications"] = 0
    for row in data.get("planned_certifications", []):
        planned = PlannedCertification(
            title=row["title"],
            status=row.get("status", "considering"),
            target_date=_d(row.get("target_date")),
            notes=row.get("notes", ""),
            created_at=_dt(row.get("created_at")),
        )
        session.add(planned)
        session.flush()
        note("planned_certification", planned.id)
        counts["planned_certifications"] += 1

    counts["external_links"] = 0
    for row in data.get("external_links", []):
        link = ExternalLink(
            label=row["label"],
            url=row["url"],
            created_at=_dt(row.get("created_at")),
            include_in_resume=row.get("include_in_resume", False),
        )
        session.add(link)
        session.flush()
        note("external_link", link.id)
        counts["external_links"] += 1

    counts["bookmarks"] = 0
    for row in data.get("bookmarks", []):
        bookmark = Bookmark(
            url=row["url"], title=row["title"], memo=row.get("memo", ""), created_at=_dt(row.get("created_at"))
        )
        session.add(bookmark)
        session.flush()
        note("bookmark", bookmark.id)
        counts["bookmarks"] += 1

    counts["career_goals"] = 0
    for row in data.get("career_goals", []):
        # Same closed-set check app/routers/goals.py::update_goal enforces
        # for the live API — CareerGoal.horizon is keyed/looked-up by a
        # fixed 3-value set (HORIZONS) everywhere else it's read, so an
        # unrecognized value here would just become a permanently invisible
        # orphan row rather than anything a restore should recreate.
        if row["horizon"] not in HORIZONS:
            continue
        existing = session.get(CareerGoal, row["horizon"])
        if existing is None:
            session.add(
                CareerGoal(
                    horizon=row["horizon"],
                    description=row.get("description", ""),
                    include_in_resume=row.get("include_in_resume", False),
                )
            )
            note("career_goal", row["horizon"])
            counts["career_goals"] += 1
        elif not existing.description.strip():
            existing.description = row.get("description", "")
            session.add(existing)
            note("career_goal", row["horizon"])
            counts["career_goals"] += 1

    counts["career_goal_history"] = 0
    for row in data.get("career_goal_history", []):
        entry = CareerGoalHistory(
            horizon=row["horizon"], description=row["description"], created_at=_dt(row.get("created_at"))
        )
        session.add(entry)
        session.flush()
        note("career_goal_history", entry.id)
        counts["career_goal_history"] += 1

    counts["reflection_log"] = 0
    for row in data.get("reflection_log", []):
        entry = ReflectionLog(created_at=_dt(row.get("created_at")), note=row.get("note", ""))
        session.add(entry)
        session.flush()
        note("reflection_log", entry.id)
        counts["reflection_log"] += 1

    counts["career_vision"] = 0
    for row in data.get("career_vision", []):
        existing = session.get(CareerVision, 1)
        if existing is None:
            session.add(
                CareerVision(
                    id=1,
                    content=row.get("content", ""),
                    updated_at=_dt(row.get("updated_at")),
                    include_in_resume=row.get("include_in_resume", False),
                )
            )
            note("career_vision", "1")
            counts["career_vision"] += 1
        elif not existing.content.strip():
            existing.content = row.get("content", "")
            existing.updated_at = _dt(row.get("updated_at")) or existing.updated_at
            session.add(existing)
            note("career_vision", "1")
            counts["career_vision"] += 1

    counts["personal_values"] = 0
    for row in data.get("personal_values", []):
        existing = session.get(PersonalValues, 1)
        if existing is None:
            session.add(
                PersonalValues(
                    id=1,
                    content=row.get("content", ""),
                    updated_at=_dt(row.get("updated_at")),
                    include_in_resume=row.get("include_in_resume", True),
                )
            )
            note("personal_values", "1")
            counts["personal_values"] += 1
        elif not existing.content.strip():
            existing.content = row.get("content", "")
            existing.updated_at = _dt(row.get("updated_at")) or existing.updated_at
            session.add(existing)
            note("personal_values", "1")
            counts["personal_values"] += 1

    counts["resume_exports"] = 0
    for row in data.get("resume_exports", []):
        snapshot = ExportSnapshot(
            content=row["content"],
            generated_at=_dt(row.get("generated_at")),
            edited_at=_dt(row.get("edited_at")),
        )
        session.add(snapshot)
        session.flush()
        note("resume_export", snapshot.id)
        counts["resume_exports"] += 1

    counts["resume_templates"] = 0
    for row in data.get("resume_templates", []):
        file_content_b64 = row.get("file_content_base64")
        if not file_content_b64:
            continue  # backup captured only the path, or the file was missing when exported
        dest = RESUME_TEMPLATE_DIR / f"{uuid.uuid4()}.docx"
        dest.write_bytes(base64.b64decode(file_content_b64))
        # is_selected is deliberately never imported — same reasoning as
        # SelfPR below: an import must never silently change which
        # template generation defaults to.
        template = ResumeTemplate(
            name=row.get("name", "Untitled"),
            file_path=str(dest),
            section_formats=row.get("section_formats", "{}"),
            uploaded_at=_dt(row.get("uploaded_at")),
        )
        session.add(template)
        session.flush()
        note("resume_template", template.id)
        counts["resume_templates"] += 1

    counts["resume_md_templates"] = 0
    for row in data.get("resume_md_templates", []):
        file_content_b64 = row.get("file_content_base64")
        if not file_content_b64:
            continue  # backup captured only the path, or the file was missing when exported
        dest = RESUME_MD_TEMPLATE_DIR / f"{uuid.uuid4()}.md"
        dest.write_bytes(base64.b64decode(file_content_b64))
        # is_selected is deliberately never imported — same reasoning as
        # resume_templates above.
        md_template = ResumeMdTemplate(
            name=row.get("name", "Untitled"),
            file_path=str(dest),
            section_formats=row.get("section_formats", "{}"),
            uploaded_at=_dt(row.get("uploaded_at")),
        )
        session.add(md_template)
        session.flush()
        note("resume_md_template", md_template.id)
        counts["resume_md_templates"] += 1

    portfolio_item_id_map: dict[str, str] = {}
    for row in data.get("portfolio_items", []):
        mapped_project_id = project_id_map.get(row.get("project_id")) if row.get("project_id") else None
        project = session.get(Project, mapped_project_id) if mapped_project_id else None
        # Same invariant app/routers/portfolio.py::_validate_project_id
        # enforces for the live API — only a standalone project (no
        # employment_id) may be linked. A backup from before that rule
        # existed, or a hand-edited one, could otherwise restore a
        # PortfolioItem pointing at an employer-tied project; drop the
        # association rather than reject the whole row, the same way an
        # unresolvable evidence_id/employment_id above is dropped to None.
        item = PortfolioItem(
            title=row["title"],
            description=row.get("description", ""),
            project_id=mapped_project_id if project and project.employment_id is None else None,
            created_at=_dt(row.get("created_at")),
            include_in_resume=row.get("include_in_resume", False),
        )
        session.add(item)
        session.flush()
        portfolio_item_id_map[row["id"]] = item.id
        note("portfolio_item", item.id)
    counts["portfolio_items"] = len(portfolio_item_id_map)

    counts["portfolio_links"] = 0
    for row in data.get("portfolio_links", []):
        item_id = portfolio_item_id_map.get(row["portfolio_item_id"])
        if not item_id:
            continue
        link = PortfolioLink(
            portfolio_item_id=item_id,
            label=row["label"],
            url=row["url"],
            created_at=_dt(row.get("created_at")),
        )
        session.add(link)
        session.flush()
        note("portfolio_link", link.id)
        counts["portfolio_links"] += 1

    counts["portfolio_files"] = 0
    for row in data.get("portfolio_files", []):
        item_id = portfolio_item_id_map.get(row["portfolio_item_id"])
        file_content_b64 = row.get("file_content_base64")
        if not item_id or not file_content_b64:
            continue  # orphaned row, or backup captured no file content
        suffix = Path(row.get("original_filename", "")).suffix
        dest = Path(os.path.normpath(os.path.join(PORTFOLIO_DIR, f"{uuid.uuid4()}{suffix}")))
        if not str(dest).startswith(str(PORTFOLIO_DIR) + os.sep):
            raise ValueError(f"invalid portfolio file suffix: {suffix!r}")
        dest.write_bytes(base64.b64decode(file_content_b64))
        pf = PortfolioFile(
            portfolio_item_id=item_id,
            original_filename=row.get("original_filename", dest.name),
            file_path=str(dest),
            content_type=row.get("content_type", ""),
            size_bytes=row.get("size_bytes", 0),
            uploaded_at=_dt(row.get("uploaded_at")),
        )
        session.add(pf)
        session.flush()
        note("portfolio_file", pf.id)
        counts["portfolio_files"] += 1

    counts["self_prs"] = 0
    for row in data.get("self_prs", []):
        # is_selected is deliberately never imported — importing adds
        # historical records, it must never silently change which entry
        # the resume currently uses, or violate the "at most one selected
        # row" invariant that app/services.py::select_only keeps.
        entry = SelfPR(content=row["content"], created_at=_dt(row.get("created_at")))
        session.add(entry)
        session.flush()
        note("self_pr", entry.id)
        counts["self_prs"] += 1

    counts["self_feedback"] = 0
    for row in data.get("self_feedback", []):
        entry = SelfFeedback(
            entry_date=_d(row["entry_date"]),
            accomplishments=row.get("accomplishments", ""),
            reflection=row.get("reflection", ""),
            next_steps=row.get("next_steps", ""),
            created_at=_dt(row.get("created_at")),
            updated_at=_dt(row.get("updated_at")),
        )
        session.add(entry)
        session.flush()
        note("self_feedback", entry.id)
        counts["self_feedback"] += 1

    consult_session_id_map: dict[str, str] = {}
    for row in data.get("consult_sessions", []):
        consult_session = ConsultSession(
            title=row.get("title", ""),
            target_industry=row.get("target_industry"),
            agent_id=row.get("agent_id"),
            created_at=_dt(row.get("created_at")),
            updated_at=_dt(row.get("updated_at")),
        )
        session.add(consult_session)
        session.flush()
        consult_session_id_map[row["id"]] = consult_session.id
        note("consult_session", consult_session.id)
    counts["consult_sessions"] = len(consult_session_id_map)

    counts["consult_messages"] = 0
    for row in data.get("consult_messages", []):
        session_id = consult_session_id_map.get(row["session_id"])
        if not session_id:
            continue
        message = ConsultMessage(
            session_id=session_id,
            role=row["role"],
            content=row["content"],
            created_at=_dt(row.get("created_at")),
        )
        session.add(message)
        session.flush()
        note("consult_message", message.id)
        counts["consult_messages"] += 1

    counts["personal_info"] = 0
    for row in data.get("personal_info", []):
        # Only imported if no PersonalInfo row exists yet on this instance —
        # unlike career_vision's per-field "only if still blank" merge, this
        # is all-or-nothing, since partially merging one person's name with
        # another's address makes no sense.
        if session.get(PersonalInfo, 1) is not None:
            break
        photo_path = None
        photo_content_b64 = row.get("photo_content_base64")
        if photo_content_b64:
            photo_path = str(PERSONAL_INFO_DIR / f"{uuid.uuid4()}.jpg")
            Path(photo_path).write_bytes(base64.b64decode(photo_content_b64))
        info = PersonalInfo(
            id=1,
            name=row.get("name", ""),
            name_kana=row.get("name_kana", ""),
            birthdate=_d(row.get("birthdate")),
            postal_code=row.get("postal_code", ""),
            address=row.get("address", ""),
            address_kana=row.get("address_kana", ""),
            phone=row.get("phone", ""),
            email=row.get("email", ""),
            photo_path=photo_path,
            updated_at=_dt(row.get("updated_at")),
        )
        session.add(info)
        note("personal_info", "1")
        counts["personal_info"] += 1

    counts["rirekisho_templates"] = 0
    for row in data.get("rirekisho_templates", []):
        file_content_b64 = row.get("file_content_base64")
        if not file_content_b64:
            continue  # backup captured only the path, or the file was missing when exported
        dest = RIREKISHO_TEMPLATE_DIR / f"{uuid.uuid4()}.docx"
        dest.write_bytes(base64.b64decode(file_content_b64))
        # is_selected is deliberately never imported — same reasoning as
        # resume_templates above.
        template = RirekishoTemplate(
            name=row.get("name", "Untitled"),
            file_path=str(dest),
            uploaded_at=_dt(row.get("uploaded_at")),
        )
        session.add(template)
        session.flush()
        note("rirekisho_template", template.id)
        counts["rirekisho_templates"] += 1

    session.commit()
    return counts
