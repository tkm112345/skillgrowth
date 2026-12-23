from sqlmodel import Session, select

from app.models import (
    ActivityType,
    CareerGoal,
    CareerVision,
    Education,
    Employment,
    ExternalLink,
    LearningActivity,
    PersonalValues,
    PortfolioItem,
    PortfolioLink,
    Project,
    SelfPR,
    Skill,
)
from app.services import skill_experience_years

SECTION_HEADERS = {
    "self_pr": "## Self PR",
    "vision": "## Vision",
    "goals": "## Career Goals",
    "work_history": "## Work History",
    "other_projects": "## Other Projects",
    "education": "## Education",
    "skills": "## Skills",
    "certifications": "## Certifications",
    "activities": "## Activities & Links",
    "personal_values": "## Personal Values",
}

GOAL_HORIZON_LABELS = {"this_year": "This year", "5_years": "5 years", "10_years": "10 years"}


def _period(start, end, present_label: str = "Present") -> str:
    s = start.isoformat() if start else "?"
    e = end.isoformat() if end else present_label
    return f"{s} – {e}"


def _experience_label(years: float) -> str:
    whole = int(years)
    if whole < 1:
        return "<1 yr"
    return f"{whole} yr" if whole == 1 else f"{whole} yrs"


def gather_resume_context(session: Session) -> dict:
    """Collect resume data from structured records only — no LLM call.
    Shared by the Markdown builder and the Word-template renderer, so the
    two output formats never drift apart on what data they include."""
    selected_pr = session.exec(select(SelfPR).where(SelfPR.is_selected == True)).first()  # noqa: E712
    if selected_pr is None:
        # No entry explicitly selected (e.g. none ever chosen, or all
        # created before this feature existed) — fall back to the latest.
        selected_pr = session.exec(select(SelfPR).order_by(SelfPR.created_at.desc())).first()

    employment_rows = session.exec(select(Employment).order_by(Employment.start_date.desc())).all()
    projects = session.exec(select(Project)).all()
    projects_by_employment: dict[str, list[Project]] = {}
    standalone_projects: list[Project] = []
    for p in projects:
        if p.employment_id:
            projects_by_employment.setdefault(p.employment_id, []).append(p)
        else:
            standalone_projects.append(p)

    def project_dict(proj: Project) -> dict:
        return {
            "title": proj.title,
            "role": proj.role,
            "period": _period(proj.start_date, proj.end_date),
            "description": proj.description,
        }

    employment = [
        {
            "title": emp.company + (f" / {emp.department}" if emp.department else ""),
            "role": emp.role,
            "period": _period(emp.start_date, emp.end_date),
            "projects": [project_dict(p) for p in projects_by_employment.get(emp.id, [])],
        }
        for emp in employment_rows
    ]

    education_rows = session.exec(select(Education).order_by(Education.start_date.desc())).all()
    education = [
        {
            "school": edu.school,
            "header": " ".join(part for part in [edu.degree, edu.major] if part),
            "period": _period(edu.start_date, edu.end_date, present_label="?"),
            "achievements": edu.achievements,
        }
        for edu in education_rows
    ]

    skills = session.exec(
        select(Skill).where(Skill.include_in_resume == True).order_by(Skill.name)  # noqa: E712
    ).all()
    experience = skill_experience_years(session)
    skills_by_category: dict[str, list[str]] = {}
    for s in skills:
        label = f"{s.name} ({_experience_label(experience[s.id])})" if s.id in experience else s.name
        skills_by_category.setdefault(s.category, []).append(label)

    certification_rows = session.exec(
        select(LearningActivity)
        .where(LearningActivity.activity_type == "certification", LearningActivity.include_in_resume == True)  # noqa: E712
        .order_by(LearningActivity.activity_date.desc())
    ).all()
    certifications = [
        {"title": cert.title, "date": cert.activity_date.isoformat() if cert.activity_date else ""}
        for cert in certification_rows
    ]

    vision_row = session.get(CareerVision, 1)
    vision = None
    if vision_row is not None and vision_row.include_in_resume and vision_row.content.strip():
        vision = vision_row.content

    goal_rows = session.exec(select(CareerGoal)).all()
    goals = [
        {"horizon": g.horizon, "label": GOAL_HORIZON_LABELS.get(g.horizon, g.horizon), "description": g.description}
        for g in goal_rows
        if g.include_in_resume and g.description.strip()
    ]

    link_rows = session.exec(select(ExternalLink).where(ExternalLink.include_in_resume == True)).all()  # noqa: E712
    links = [{"label": link.label, "url": link.url} for link in link_rows]

    # Type-level gate (ActivityType.include_in_resume) decides which
    # activity types are eligible at all; the row-level
    # LearningActivity.include_in_resume then hides individual entries of
    # an otherwise-eligible type. "certification" is excluded here — it
    # already has its own Certifications section above.
    resume_worthy_types = [
        t.label
        for t in session.exec(select(ActivityType).where(ActivityType.include_in_resume == True)).all()  # noqa: E712
    ]
    talk_rows = session.exec(
        select(LearningActivity)
        .where(
            LearningActivity.activity_type != "certification",
            LearningActivity.activity_type.in_(resume_worthy_types),
            LearningActivity.include_in_resume == True,  # noqa: E712
        )
        .order_by(LearningActivity.activity_date.desc())
    ).all()
    talks = [
        {
            "activity_type": t.activity_type,
            "title": t.title,
            "date": t.activity_date.isoformat() if t.activity_date else "",
        }
        for t in talk_rows
    ]

    portfolio_rows = session.exec(
        select(PortfolioItem).where(PortfolioItem.include_in_resume == True)  # noqa: E712
    ).all()
    portfolio_item_ids = [p.id for p in portfolio_rows]
    portfolio_links_by_item: dict[str, list[dict]] = {}
    if portfolio_item_ids:
        for pl in session.exec(
            select(PortfolioLink).where(PortfolioLink.portfolio_item_id.in_(portfolio_item_ids))
        ).all():
            portfolio_links_by_item.setdefault(pl.portfolio_item_id, []).append({"label": pl.label, "url": pl.url})
    # PortfolioFile is deliberately not included — its download URL is
    # local to this instance and wouldn't resolve for someone reading a
    # resume sent outside it.
    portfolio = [
        {"title": p.title, "description": p.description, "links": portfolio_links_by_item.get(p.id, [])}
        for p in portfolio_rows
    ]

    values_row = session.get(PersonalValues, 1)
    personal_values = None
    if values_row is not None and values_row.include_in_resume and values_row.content.strip():
        personal_values = values_row.content

    return {
        # None when no SelfPR row exists at all; "" is a valid (if unusual)
        # value for a row that exists but is empty — the two must stay
        # distinguishable so build_resume_markdown can match its old
        # "if selected_pr:" (object-presence) behavior exactly.
        "self_pr": selected_pr.content if selected_pr is not None else None,
        "vision": vision,
        "goals": goals,
        "employment": employment,
        "standalone_projects": [project_dict(p) for p in standalone_projects],
        "education": education,
        "skills_by_category": skills_by_category,
        "certifications": certifications,
        "activities": {"links": links, "portfolio": portfolio, "talks": talks},
        "personal_values": personal_values,
    }


def build_resume_markdown(session: Session) -> str:
    """Assemble a resume as Markdown from structured records only — no LLM
    call. Sections follow a fixed order and fixed headings every time, so
    the output is deterministic and reproducible from the same data."""
    ctx = gather_resume_context(session)
    lines: list[str] = ["# Resume", ""]

    if ctx["self_pr"] is not None:
        lines += [SECTION_HEADERS["self_pr"], "", ctx["self_pr"], ""]

    if ctx["vision"]:
        lines += [SECTION_HEADERS["vision"], "", ctx["vision"], ""]

    if ctx["goals"]:
        lines.append(SECTION_HEADERS["goals"])
        lines.append("")
        for goal in ctx["goals"]:
            lines.append(f"- **{goal['label']}**: {goal['description']}")
        lines.append("")

    if ctx["employment"]:
        lines.append(SECTION_HEADERS["work_history"])
        lines.append("")
        for emp in ctx["employment"]:
            lines.append(f"### {emp['title']}")
            lines.append(f"{emp['role']} ({emp['period']})")
            lines.append("")
            for proj in emp["projects"]:
                lines.append(f"- **{proj['title']}** — {proj['role']} ({proj['period']})")
                if proj["description"]:
                    lines.append(f"  {proj['description']}")
            lines.append("")

    if ctx["standalone_projects"]:
        lines.append(SECTION_HEADERS["other_projects"])
        lines.append("")
        for proj in ctx["standalone_projects"]:
            lines.append(f"- **{proj['title']}** — {proj['role']} ({proj['period']})")
            if proj["description"]:
                lines.append(f"  {proj['description']}")
        lines.append("")

    if ctx["education"]:
        lines.append(SECTION_HEADERS["education"])
        lines.append("")
        for edu in ctx["education"]:
            lines.append(f"### {edu['school']}")
            lines.append(f"{edu['header']} ({edu['period']})".strip())
            if edu["achievements"]:
                lines.append(edu["achievements"])
            lines.append("")

    if ctx["skills_by_category"]:
        lines.append(SECTION_HEADERS["skills"])
        lines.append("")
        for category in sorted(ctx["skills_by_category"]):
            lines.append(f"- **{category}**: {', '.join(ctx['skills_by_category'][category])}")
        lines.append("")

    if ctx["certifications"]:
        lines.append(SECTION_HEADERS["certifications"])
        lines.append("")
        for cert in ctx["certifications"]:
            date_suffix = f" ({cert['date']})" if cert["date"] else ""
            lines.append(f"- {cert['title']}{date_suffix}")
        lines.append("")

    activities = ctx["activities"]
    if activities["links"] or activities["portfolio"] or activities["talks"]:
        lines.append(SECTION_HEADERS["activities"])
        lines.append("")
        for link in activities["links"]:
            lines.append(f"- [{link['label']}]({link['url']})")
        for item in activities["portfolio"]:
            suffix = f" — {item['description']}" if item["description"] else ""
            lines.append(f"- **{item['title']}**{suffix}")
            for link in item["links"]:
                lines.append(f"  - [{link['label']}]({link['url']})")
        for talk in activities["talks"]:
            date_suffix = f" ({talk['date']})" if talk["date"] else ""
            lines.append(f"- {talk['activity_type']}: {talk['title']}{date_suffix}")
        lines.append("")

    if ctx["personal_values"]:
        lines += [SECTION_HEADERS["personal_values"], "", ctx["personal_values"], ""]

    return "\n".join(lines).rstrip() + "\n"
