import os.path
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session, text

from app.basic_auth import setup_basic_auth
from app.db import engine, init_db
from app.extensions import load_extensions
from app.llm import LLMRequestError
from app.logging_config import setup_logging
from app.mcp_server import setup_mcp
from app.routers import (
    ai,
    backup,
    bookmarks,
    consult,
    evidence,
    export,
    extensions,
    goals,
    graph,
    learning,
    personal_info,
    personal_values,
    planned_certifications,
    portfolio,
    profile,
    resume_import,
    resume_md_templates,
    resume_templates,
    rirekisho_templates,
    search,
    self_feedback,
    self_pr,
    settings,
    skills,
    vision,
)
from app.security import setup_security

VERSION = (Path(__file__).resolve().parent.parent / "VERSION").read_text().strip()

app = FastAPI(title="skillgrowth", version=VERSION)
setup_basic_auth(app)
setup_security(app)


@app.exception_handler(LLMRequestError)
def handle_llm_request_error(request: Request, exc: LLMRequestError) -> JSONResponse:
    return JSONResponse(status_code=502, content={"detail": f"LLM request failed: {exc}"})


@app.get("/api/version")
def get_version() -> dict:
    return {"version": VERSION}


@app.get("/api/health")
def get_health() -> JSONResponse:
    try:
        with Session(engine) as session:
            session.exec(text("SELECT 1"))
    except Exception:
        return JSONResponse(status_code=503, content={"status": "error"})
    return JSONResponse(status_code=200, content={"status": "ok"})


app.include_router(evidence.router)
app.include_router(skills.router)
app.include_router(export.router)
app.include_router(settings.router)
app.include_router(goals.router)
app.include_router(profile.router)
app.include_router(learning.router)
app.include_router(backup.router)
app.include_router(ai.router)
app.include_router(self_pr.router)
app.include_router(vision.router)
app.include_router(personal_values.router)
app.include_router(consult.router)
app.include_router(resume_templates.router)
app.include_router(resume_md_templates.router)
app.include_router(portfolio.router)
app.include_router(self_feedback.router)
app.include_router(search.router)
app.include_router(graph.router)
app.include_router(personal_info.router)
app.include_router(rirekisho_templates.router)
app.include_router(resume_import.router)
app.include_router(bookmarks.router)
app.include_router(planned_certifications.router)
app.include_router(extensions.router)

# Extensions may add routes, so this also has to run before setup_mcp and
# the SPA fallback route below (see app/extensions.py).
load_extensions(app)

# Must come after every include_router above (reads the app's OpenAPI
# schema at construction time) and before the SPA fallback route below
# (a catch-all that would otherwise shadow /mcp).
setup_mcp(app)


@app.on_event("startup")
def on_startup():
    setup_logging()
    init_db()


FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"

if FRONTEND_DIST.exists():
    DIST_ROOT = FRONTEND_DIST.resolve()
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}")
    def spa_fallback(full_path: str):
        # Serves files copied into dist from frontend/public (favicon.png,
        # icons.svg, ...) directly; anything else falls back to index.html
        # so client-side routing can take over.
        candidate = os.path.normpath(os.path.join(DIST_ROOT, full_path))
        if full_path and candidate.startswith(str(DIST_ROOT) + os.sep) and os.path.isfile(candidate):
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST / "index.html")
