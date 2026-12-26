from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session

from app import extensions
from app.db import get_session
from app.models import Settings

router = APIRouter(prefix="/api/extensions", tags=["extensions"])


class ExtensionToggleIn(BaseModel):
    enabled: bool


def _disabled(session: Session) -> set[str]:
    return extensions.parse_disabled(session.get(Settings, 1).disabled_extensions)


def _out(ext: extensions.Extension, disabled: set[str]) -> dict:
    return {
        "id": ext.id,
        "name": ext.name,
        "kind": ext.kind,
        "description": ext.description,
        # consult_agents: the Settings toggle. python: active only when
        # every required env var is set (never toggled from the UI, since
        # its secrets live in the environment).
        "enabled": ext.id not in disabled if ext.kind == "consult_agents" else ext.env_ready,
        "toggleable": ext.kind == "consult_agents",
        "required_env": ext.required_env,
        "agent_count": len(ext.agents),
    }


@router.get("")
def list_extensions(session: Session = Depends(get_session)) -> list[dict]:
    disabled = _disabled(session)
    return [_out(ext, disabled) for ext in extensions.list_extensions()]


@router.put("/{extension_id}")
def toggle_extension(extension_id: str, payload: ExtensionToggleIn, session: Session = Depends(get_session)) -> dict:
    ext = extensions.get_extension(extension_id)
    if ext is None:
        raise HTTPException(status_code=404, detail="Extension not found")
    if ext.kind != "consult_agents":
        raise HTTPException(status_code=400, detail="This extension is configured through environment variables")
    settings = session.get(Settings, 1)
    disabled = extensions.parse_disabled(settings.disabled_extensions)
    if payload.enabled:
        disabled.discard(extension_id)
    else:
        disabled.add(extension_id)
    settings.disabled_extensions = ",".join(sorted(disabled))
    session.add(settings)
    session.commit()
    return _out(ext, disabled)


@router.get("/agents")
def list_agents(session: Session = Depends(get_session)) -> list[dict]:
    return [
        {
            "id": a.id,
            "extension_id": a.extension_id,
            "name_ja": a.name_ja,
            "name_en": a.name_en,
            "description_ja": a.description_ja,
            "description_en": a.description_en,
        }
        for a in extensions.list_agents(_disabled(session))
    ]
