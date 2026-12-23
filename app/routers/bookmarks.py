import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from app import services
from app.db import get_session
from app.models import Bookmark

router = APIRouter(prefix="/api/bookmarks", tags=["bookmarks"])


class BookmarkIn(BaseModel):
    url: str
    title: str
    memo: str = ""


class BookmarkCreateIn(BookmarkIn):
    # Create-only, sent by the PWA's offline queue (see TextEvidenceIn in
    # app/routers/evidence.py).
    id: Optional[uuid.UUID] = None
    captured_at: Optional[datetime] = None


@router.get("", operation_id="list_bookmarks")
def list_bookmarks(session: Session = Depends(get_session)) -> list[Bookmark]:
    return session.exec(select(Bookmark).order_by(Bookmark.created_at.desc())).all()


@router.post("", operation_id="add_bookmark")
def create_bookmark(payload: BookmarkCreateIn, session: Session = Depends(get_session)) -> Bookmark:
    bookmark_id = str(payload.id) if payload.id else None
    if bookmark_id is not None:
        existing = session.get(Bookmark, bookmark_id)
        if existing is not None:
            return existing
    url = payload.url.strip()
    title = payload.title.strip()
    if not url or not title:
        raise HTTPException(status_code=400, detail="URL and title cannot be empty")
    bookmark = Bookmark(url=url, title=title, memo=payload.memo)
    if bookmark_id is not None:
        bookmark.id = bookmark_id
    if payload.captured_at is not None:
        bookmark.created_at = services.clamp_to_now(payload.captured_at)
    session.add(bookmark)
    session.commit()
    session.refresh(bookmark)
    return bookmark


@router.put("/{bookmark_id}", operation_id="update_bookmark")
def update_bookmark(bookmark_id: str, payload: BookmarkIn, session: Session = Depends(get_session)) -> Bookmark:
    bookmark = session.get(Bookmark, bookmark_id)
    if bookmark is None:
        raise HTTPException(status_code=404, detail="Bookmark not found")
    url = payload.url.strip()
    title = payload.title.strip()
    if not url or not title:
        raise HTTPException(status_code=400, detail="URL and title cannot be empty")
    bookmark.url = url
    bookmark.title = title
    bookmark.memo = payload.memo
    session.add(bookmark)
    session.commit()
    session.refresh(bookmark)
    return bookmark


@router.delete("/{bookmark_id}")
def delete_bookmark(bookmark_id: str, session: Session = Depends(get_session)):
    bookmark = session.get(Bookmark, bookmark_id)
    if bookmark:
        session.delete(bookmark)
        session.commit()
    return {"ok": True}
