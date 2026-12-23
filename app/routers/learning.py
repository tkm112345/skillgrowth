import uuid
from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from app import services
from app.db import get_session
from app.models import ActivityType, LearningActivity, Settings, Skill

router = APIRouter(prefix="/api/learning", tags=["learning"])


class LearningActivityIn(BaseModel):
    activity_type: str
    title: str
    activity_date: Optional[date] = None
    expiry_date: Optional[date] = None
    notes: str = ""


class LearningActivityCreateIn(LearningActivityIn):
    # Create-only, sent by the PWA's offline queue (see TextEvidenceIn in
    # app/routers/evidence.py). The id is reused for the backing
    # EvidenceEntry too, so a resend after a half-finished create can't
    # leave a duplicate feed entry behind.
    id: Optional[uuid.UUID] = None
    captured_at: Optional[datetime] = None


class LearningResumeInclusionIn(BaseModel):
    include_in_resume: bool


class ActivityTypeIn(BaseModel):
    label: str


class ActivityTypeResumeInclusionIn(BaseModel):
    include_in_resume: bool


class LearningResult(BaseModel):
    activity: LearningActivity
    linked_skills: list[Skill]


@router.get("", operation_id="list_learning_activities")
def list_learning(session: Session = Depends(get_session)) -> list[LearningActivity]:
    return session.exec(select(LearningActivity).order_by(LearningActivity.activity_date.desc())).all()


@router.post("", operation_id="add_learning_activity")
def create_learning(payload: LearningActivityCreateIn, session: Session = Depends(get_session)) -> LearningResult:
    activity_id = str(payload.id) if payload.id else None
    if activity_id is not None:
        existing = session.get(LearningActivity, activity_id)
        if existing is not None:
            return LearningResult(activity=existing, linked_skills=[])
    settings = session.get(Settings, 1)
    text = services.text_block(種別=payload.activity_type, タイトル=payload.title, メモ=payload.notes)
    # "certification" gets its own EvidenceEntry.source_type so the Activity
    # feed tags it the same way as the separate certificate-image upload
    # path (POST /api/evidence/image) does — every other activity_type
    # (reading, talk given/attended, other, any custom type) keeps the
    # generic "learning_activity" tag, which is the correct catch-all for
    # those.
    source_type = "certification" if payload.activity_type == "certification" else "learning_activity"
    entry, linked = services.record_evidence_and_extract(
        session, source_type, text, settings, entry_id=activity_id, created_at=payload.captured_at
    )
    activity = LearningActivity(**payload.model_dump(exclude={"id", "captured_at"}), evidence_id=entry.id)
    if activity_id is not None:
        activity.id = activity_id
    session.add(activity)
    session.commit()
    session.refresh(activity)
    return LearningResult(activity=activity, linked_skills=linked)


@router.put("/{activity_id}", operation_id="update_learning_activity")
def update_learning(
    activity_id: str, payload: LearningActivityIn, session: Session = Depends(get_session)
) -> LearningActivity:
    activity = session.get(LearningActivity, activity_id)
    if activity is None:
        raise HTTPException(status_code=404, detail="Activity not found")
    activity.activity_type = payload.activity_type
    activity.title = payload.title
    activity.activity_date = payload.activity_date
    activity.expiry_date = payload.expiry_date
    activity.notes = payload.notes
    session.add(activity)
    session.commit()
    session.refresh(activity)
    return activity


@router.put("/{activity_id}/resume-inclusion")
def set_learning_resume_inclusion(
    activity_id: str, payload: LearningResumeInclusionIn, session: Session = Depends(get_session)
) -> LearningActivity:
    activity = session.get(LearningActivity, activity_id)
    if activity is None:
        raise HTTPException(status_code=404, detail="Activity not found")
    activity.include_in_resume = payload.include_in_resume
    session.add(activity)
    session.commit()
    session.refresh(activity)
    return activity


@router.delete("/{activity_id}")
def delete_learning(activity_id: str, session: Session = Depends(get_session)):
    activity = session.get(LearningActivity, activity_id)
    if activity:
        session.delete(activity)
        session.commit()
    return {"ok": True}


@router.get("/types", operation_id="list_activity_types")
def list_activity_types(session: Session = Depends(get_session)) -> list[ActivityType]:
    return session.exec(select(ActivityType).order_by(ActivityType.created_at.asc())).all()


@router.post("/types", operation_id="add_activity_type")
def create_activity_type(payload: ActivityTypeIn, session: Session = Depends(get_session)) -> ActivityType:
    label = payload.label.strip()
    if not label:
        raise HTTPException(status_code=400, detail="Label cannot be empty")
    if services.find_activity_type_by_label(session, label):
        raise HTTPException(status_code=400, detail="A type with this name already exists")
    activity_type = ActivityType(label=label)
    session.add(activity_type)
    session.commit()
    session.refresh(activity_type)
    return activity_type


@router.put("/types/{type_id}")
def update_activity_type(
    type_id: str, payload: ActivityTypeIn, session: Session = Depends(get_session)
) -> ActivityType:
    activity_type = session.get(ActivityType, type_id)
    if activity_type is None:
        raise HTTPException(status_code=404, detail="Activity type not found")
    if activity_type.is_protected:
        raise HTTPException(status_code=400, detail="This type cannot be renamed")
    label = payload.label.strip()
    if not label:
        raise HTTPException(status_code=400, detail="Label cannot be empty")
    duplicate = services.find_activity_type_by_label(session, label)
    if duplicate and duplicate.id != type_id:
        raise HTTPException(status_code=400, detail="A type with this name already exists")
    activity_type.label = label
    activity_type.translation_key = None
    session.add(activity_type)
    session.commit()
    session.refresh(activity_type)
    return activity_type


@router.put("/types/{type_id}/resume-inclusion", operation_id="set_activity_type_resume_inclusion")
def set_activity_type_resume_inclusion(
    type_id: str, payload: ActivityTypeResumeInclusionIn, session: Session = Depends(get_session)
) -> ActivityType:
    activity_type = session.get(ActivityType, type_id)
    if activity_type is None:
        raise HTTPException(status_code=404, detail="Activity type not found")
    activity_type.include_in_resume = payload.include_in_resume
    session.add(activity_type)
    session.commit()
    session.refresh(activity_type)
    return activity_type


@router.delete("/types/{type_id}")
def delete_activity_type(type_id: str, session: Session = Depends(get_session)):
    activity_type = session.get(ActivityType, type_id)
    if activity_type:
        if activity_type.is_protected:
            raise HTTPException(status_code=400, detail="This type cannot be deleted")
        session.delete(activity_type)
        session.commit()
    return {"ok": True}
