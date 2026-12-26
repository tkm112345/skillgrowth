import uuid
from collections import Counter
from datetime import datetime, timezone, tzinfo
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pymupdf
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlmodel import Session, select

from app import llm, services
from app.db import UPLOAD_DIR, get_session
from app.models import Education, Employment, EvidenceEntry, LearningActivity, Project, Settings, Skill, SkillLink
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


class EvidenceDateIn(BaseModel):
    created_at: datetime


class EvidenceMonthCount(BaseModel):
    year: int
    month: int
    count: int


# Rows whose free text *is* an evidence entry. Deleting the entry under one
# of them would leave the row pointing at nothing, so those are deleted from
# their own page (which owns the entry), not from the Activity feed.
OWNER_MODELS = (Education, Employment, Project, LearningActivity)


def _owned_evidence_ids(session: Session, evidence_ids: list[str]) -> set[str]:
    owned: set[str] = set()
    for model in OWNER_MODELS:
        owned.update(session.exec(select(model.evidence_id).where(model.evidence_id.in_(evidence_ids))).all())
    return owned


def _zone(tz: str | None) -> tzinfo:
    """The browser's IANA time zone, or UTC when absent/unknown (older
    clients, or a Python without tz data)."""
    if not tz:
        return timezone.utc
    try:
        return ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError):
        return timezone.utc


@router.get("")
def list_evidence(
    limit: int = 50,
    offset: int = 0,
    year: int | None = None,
    month: int | None = None,
    tz: str | None = None,
    session: Session = Depends(get_session),
) -> list[dict]:
    query = select(EvidenceEntry)
    if year is not None and month is not None:
        zone = _zone(tz)
        start = datetime(year, month, 1, tzinfo=zone)
        end = datetime(year + 1, 1, 1, tzinfo=zone) if month == 12 else datetime(year, month + 1, 1, tzinfo=zone)
        query = query.where(
            EvidenceEntry.created_at >= start.astimezone(timezone.utc),
            EvidenceEntry.created_at < end.astimezone(timezone.utc),
        )
    rows = session.exec(query.order_by(EvidenceEntry.created_at.desc()).offset(offset).limit(limit)).all()
    sample_ids = sample_record_ids(session, "evidence")
    # deletable: no row owns the entry any more (or never did), so the feed
    # can offer explicit deletion — including the text a deleted
    # project/employment/education row leaves behind.
    owned = _owned_evidence_ids(session, [row.id for row in rows])
    return [
        {**row.model_dump(mode="json"), "is_sample": row.id in sample_ids, "deletable": row.id not in owned}
        for row in rows
    ]


@router.get("/months")
def list_evidence_months(tz: str | None = None, session: Session = Depends(get_session)) -> list[EvidenceMonthCount]:
    """Entry counts per month in the caller's time zone (`tz`, an IANA name
    the frontend reads from the browser), so the month list and filter agree
    with the feed's headings, which the browser groups in local time. Bucketed
    in Python rather than SQL: SQLite can't apply a DST-aware zone."""
    zone = _zone(tz)
    counts: Counter[tuple[int, int]] = Counter()
    for created_at in session.exec(select(EvidenceEntry.created_at)).all():
        utc = created_at if created_at.tzinfo else created_at.replace(tzinfo=timezone.utc)
        local = utc.astimezone(zone)
        counts[(local.year, local.month)] += 1
    return [EvidenceMonthCount(year=y, month=m, count=c) for (y, m), c in sorted(counts.items(), reverse=True)]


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


@router.delete("/{evidence_id}")
def delete_evidence(evidence_id: str, session: Session = Depends(get_session)) -> dict:
    entry = session.get(EvidenceEntry, evidence_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Evidence not found")
    if _owned_evidence_ids(session, [evidence_id]):
        raise HTTPException(status_code=409, detail="This entry belongs to another record; delete it from that page")
    for link in session.exec(select(SkillLink).where(SkillLink.evidence_id == evidence_id)).all():
        session.delete(link)
    if entry.file_path:
        path = Path(entry.file_path).resolve()
        # file_path is only ever written by this app, but never unlink
        # anything outside the uploads directory on the strength of a DB value.
        # A restored backup can leave two entries on one file, so keep it
        # while another entry still uses it.
        shared = session.exec(
            select(EvidenceEntry.id).where(EvidenceEntry.file_path == entry.file_path, EvidenceEntry.id != entry.id)
        ).first()
        if shared is None and path.is_relative_to(UPLOAD_DIR.resolve()) and path.is_file():
            path.unlink()
    session.delete(entry)
    session.commit()
    return {"ok": True}


@router.patch("/{evidence_id}")
def update_evidence_date(
    evidence_id: str, payload: EvidenceDateIn, session: Session = Depends(get_session)
) -> EvidenceEntry:
    """Moves an entry to another point in the Activity feed, which groups by
    created_at. Future times are clamped to now, as for captured_at."""
    entry = session.get(EvidenceEntry, evidence_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Evidence not found")
    entry.created_at = services.clamp_to_now(payload.created_at)
    session.add(entry)
    session.commit()
    session.refresh(entry)
    return entry
