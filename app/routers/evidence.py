import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import pymupdf
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlmodel import Session, func, select

from app import llm, services
from app.db import UPLOAD_DIR, get_session
from app.models import EvidenceEntry, Settings, Skill
from app.routers.backup import sample_record_ids

router = APIRouter(prefix="/api/evidence", tags=["evidence"])

MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10MB, matches the portfolio upload limit

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".pdf"}


def _rasterize_first_pdf_page(data: bytes) -> bytes:
    """A certification PDF is read by the same vision model as an image, so
    it's converted to one up front rather than teaching the extraction path
    a second input type. Only page 1 is used — this app's cert upload has
    always been a single image, never a multi-page document."""
    try:
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            if doc.page_count == 0:
                raise HTTPException(status_code=400, detail="PDF has no pages")
            return doc[0].get_pixmap().tobytes("png")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=400, detail="Could not read PDF file")


class TextEvidenceIn(BaseModel):
    source_type: str
    text: str
    # Both optional, sent by the PWA's offline queue: a client-generated id
    # makes a resend idempotent, and captured_at keeps the time it was
    # written rather than the time it finally synced.
    id: Optional[uuid.UUID] = None
    captured_at: Optional[datetime] = None


class EvidenceResult(BaseModel):
    evidence: EvidenceEntry
    linked_skills: list[Skill]


class EvidenceMonthCount(BaseModel):
    year: int
    month: int
    count: int


@router.get("")
def list_evidence(
    limit: int = 50,
    offset: int = 0,
    year: int | None = None,
    month: int | None = None,
    session: Session = Depends(get_session),
) -> list[dict]:
    query = select(EvidenceEntry)
    if year is not None and month is not None:
        start = datetime(year, month, 1, tzinfo=timezone.utc)
        end = (
            datetime(year + 1, 1, 1, tzinfo=timezone.utc)
            if month == 12
            else datetime(year, month + 1, 1, tzinfo=timezone.utc)
        )
        query = query.where(EvidenceEntry.created_at >= start, EvidenceEntry.created_at < end)
    rows = session.exec(query.order_by(EvidenceEntry.created_at.desc()).offset(offset).limit(limit)).all()
    sample_ids = sample_record_ids(session, "evidence")
    return [{**row.model_dump(mode="json"), "is_sample": row.id in sample_ids} for row in rows]


@router.get("/months")
def list_evidence_months(session: Session = Depends(get_session)) -> list[EvidenceMonthCount]:
    bucket = func.strftime("%Y-%m", EvidenceEntry.created_at)
    rows = session.exec(
        select(
            func.strftime("%Y", EvidenceEntry.created_at),
            func.strftime("%m", EvidenceEntry.created_at),
            func.count(EvidenceEntry.id),
        )
        .group_by(bucket)
        .order_by(bucket.desc())
    ).all()
    return [EvidenceMonthCount(year=int(y), month=int(m), count=c) for y, m, c in rows]


@router.post("/text")
def add_text_evidence(payload: TextEvidenceIn, session: Session = Depends(get_session)) -> EvidenceResult:
    settings = session.get(Settings, 1)
    entry, linked = services.record_evidence_and_extract(
        session,
        payload.source_type,
        payload.text,
        settings,
        entry_id=str(payload.id) if payload.id else None,
        created_at=payload.captured_at,
    )
    return EvidenceResult(evidence=entry, linked_skills=linked)


@router.post("/image")
def add_image_evidence(
    source_type: str = Form("certification"),
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
) -> EvidenceResult:
    data = file.file.read()
    if len(data) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(status_code=400, detail=f"{file.filename}: file exceeds 10MB limit")

    ext = Path(file.filename or "upload.png").suffix.lower() or ".png"
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported image type: {ext}")
    if ext == ".pdf":
        data = _rasterize_first_pdf_page(data)
        ext = ".png"
    dest = UPLOAD_DIR / f"{uuid.uuid4()}{ext}"
    dest.write_bytes(data)

    entry = EvidenceEntry(source_type=source_type, raw_input=file.filename or "", file_path=str(dest))
    session.add(entry)
    session.commit()
    session.refresh(entry)

    settings = session.get(Settings, 1)
    matches = llm.extract_and_match_image(str(dest), services.existing_skills_payload(session), settings)
    linked = services.apply_matches(session, entry.id, matches)

    return EvidenceResult(evidence=entry, linked_skills=linked)
