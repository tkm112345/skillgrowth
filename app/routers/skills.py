import csv
import io
from datetime import datetime

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlmodel import Session, func, select

from app.db import get_session
from app.models import Project, Skill, SkillLink
from app.routers.backup import sample_record_ids
from app.services import skill_experience_years, upsert_skill

router = APIRouter(prefix="/api/skills", tags=["skills"])


class SkillIn(BaseModel):
    name: str
    category: str = "未分類"
    proficiency: int | None = Field(default=None, ge=1, le=5)


class SkillResumeInclusionIn(BaseModel):
    include_in_resume: bool


class SkillMention(BaseModel):
    mention_text: str
    created_at: datetime


class SkillDetail(BaseModel):
    skill: Skill
    mentions: list[SkillMention]


class CsvImportResult(BaseModel):
    imported: list[Skill]
    skipped_rows: int


@router.get("", operation_id="list_skills")
def list_skills(session: Session = Depends(get_session)):
    skills = session.exec(select(Skill).order_by(Skill.last_observed_at.desc())).all()
    counts = dict(session.exec(select(SkillLink.skill_id, func.count(SkillLink.id)).group_by(SkillLink.skill_id)).all())
    sample_ids = sample_record_ids(session, "skill")
    experience = skill_experience_years(session)
    return [
        {
            "id": s.id,
            "name": s.name,
            "category": s.category,
            "first_observed_at": s.first_observed_at,
            "last_observed_at": s.last_observed_at,
            "evidence_count": counts.get(s.id, 0),
            "include_in_resume": s.include_in_resume,
            "proficiency": s.proficiency,
            "experience_years": experience.get(s.id),
            "is_sample": s.id in sample_ids,
        }
        for s in skills
    ]


@router.post("", operation_id="add_skill")
def add_skill(payload: SkillIn, session: Session = Depends(get_session)) -> Skill:
    return upsert_skill(session, payload.name, payload.category, payload.proficiency)


@router.put("/{skill_id}", operation_id="update_skill")
def update_skill(skill_id: str, payload: SkillIn, session: Session = Depends(get_session)) -> Skill:
    skill = session.get(Skill, skill_id)
    if skill is None:
        raise HTTPException(status_code=404, detail="Skill not found")

    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Skill name cannot be empty")

    duplicate = session.exec(select(Skill).where(func.lower(Skill.name) == name.lower())).first()
    if duplicate and duplicate.id != skill_id:
        raise HTTPException(status_code=400, detail="Another skill with this name already exists")

    skill.name = name
    skill.category = payload.category.strip() or "未分類"
    skill.proficiency = payload.proficiency
    session.add(skill)
    session.commit()
    session.refresh(skill)
    return skill


@router.put("/{skill_id}/resume-inclusion")
def set_skill_resume_inclusion(
    skill_id: str, payload: SkillResumeInclusionIn, session: Session = Depends(get_session)
) -> Skill:
    skill = session.get(Skill, skill_id)
    if skill is None:
        raise HTTPException(status_code=404, detail="Skill not found")
    skill.include_in_resume = payload.include_in_resume
    session.add(skill)
    session.commit()
    session.refresh(skill)
    return skill


@router.get("/export-csv", response_class=Response)
def export_skills_csv(session: Session = Depends(get_session)) -> Response:
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(("name", "category"))
    writer.writerows(session.exec(select(Skill.name, Skill.category).order_by(Skill.last_observed_at.desc())))
    return Response(
        content=output.getvalue().encode("utf-8-sig"),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="skills.csv"'},
    )


@router.post("/import-csv")
def import_skills_csv(file: UploadFile = File(...), session: Session = Depends(get_session)) -> CsvImportResult:
    raw = file.file.read().decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(raw))

    imported: list[Skill] = []
    skipped_rows = 0
    for row in reader:
        name = (row.get("name") or "").strip()
        category = (row.get("category") or "").strip()
        skill = upsert_skill(session, name, category)
        if skill:
            imported.append(skill)
        else:
            skipped_rows += 1

    return CsvImportResult(imported=imported, skipped_rows=skipped_rows)


@router.delete("/{skill_id}")
def delete_skill(skill_id: str, session: Session = Depends(get_session)):
    skill = session.get(Skill, skill_id)
    if skill:
        for link in session.exec(select(SkillLink).where(SkillLink.skill_id == skill_id)).all():
            session.delete(link)
        session.delete(skill)
        session.commit()
    return {"ok": True}


class SkillProjectsIn(BaseModel):
    project_ids: list[str]


def _linked_project_ids(session: Session, skill_id: str) -> list[str]:
    return list(
        session.exec(
            select(Project.id)
            .join(SkillLink, SkillLink.evidence_id == Project.evidence_id)
            .where(SkillLink.skill_id == skill_id)
            .distinct()
        ).all()
    )


@router.get("/{skill_id}/projects")
def list_skill_projects(skill_id: str, session: Session = Depends(get_session)) -> dict:
    if session.get(Skill, skill_id) is None:
        raise HTTPException(status_code=404, detail="Skill not found")
    return {"project_ids": _linked_project_ids(session, skill_id)}


@router.put("/{skill_id}/projects")
def set_skill_projects(skill_id: str, payload: SkillProjectsIn, session: Session = Depends(get_session)) -> dict:
    """Replaces which projects a skill is linked to — the links experience
    years are computed from. Links on other evidence (quick updates,
    employment, certifications) are left alone. A link is made the same way
    POST /api/resume-import/link-skill makes one: on the project's own
    evidence_id."""
    skill = session.get(Skill, skill_id)
    if skill is None:
        raise HTTPException(status_code=404, detail="Skill not found")
    wanted = {}
    for project_id in payload.project_ids:
        project = session.get(Project, project_id)
        if project is None or project.evidence_id is None:
            raise HTTPException(status_code=400, detail=f"Unknown project: {project_id}")
        wanted[project.evidence_id] = project

    project_evidence_ids = set(session.exec(select(Project.evidence_id).where(Project.evidence_id.is_not(None))).all())
    for link in session.exec(select(SkillLink).where(SkillLink.skill_id == skill_id)).all():
        if link.evidence_id in project_evidence_ids and link.evidence_id not in wanted:
            session.delete(link)
        wanted.pop(link.evidence_id, None)
    for evidence_id in wanted:
        session.add(SkillLink(evidence_id=evidence_id, skill_id=skill_id, mention_text=skill.name))
    session.commit()
    return {"project_ids": _linked_project_ids(session, skill_id)}


class SkillActionMonthCount(BaseModel):
    year: int
    month: int
    count: int


@router.get("/action-counts", operation_id="get_skill_action_counts")
def skill_action_counts(session: Session = Depends(get_session)) -> list[SkillActionMonthCount]:
    bucket = func.strftime("%Y-%m", SkillLink.created_at)
    rows = session.exec(
        select(
            func.strftime("%Y", SkillLink.created_at),
            func.strftime("%m", SkillLink.created_at),
            func.count(SkillLink.id),
        )
        .group_by(bucket)
        .order_by(bucket.asc())
    ).all()
    return [SkillActionMonthCount(year=int(y), month=int(m), count=c) for y, m, c in rows]


@router.get("/{skill_id}", operation_id="get_skill_detail")
def skill_detail(skill_id: str, session: Session = Depends(get_session)) -> SkillDetail:
    skill = session.get(Skill, skill_id)
    if skill is None:
        raise HTTPException(status_code=404, detail="Skill not found")
    links = session.exec(select(SkillLink).where(SkillLink.skill_id == skill_id)).all()
    return SkillDetail(
        skill=skill,
        mentions=[SkillMention(mention_text=link.mention_text, created_at=link.created_at) for link in links],
    )
