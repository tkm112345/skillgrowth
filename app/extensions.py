"""Extension loader.

An extension is a directory holding a `manifest.toml`. Directories are
scanned from the bundled `extensions/` folder first, then from
`$SKILLGROWTH_EXTENSIONS_DIR` (if set), so a user extension with the same
id replaces the bundled one.

Two kinds exist:

- `consult_agents`: data only. Every `agents/*.md` file is one Career
  Consult persona — TOML front matter between `+++` lines, then the
  persona prompt as the body. Toggled on/off from the Settings page
  (`Settings.disabled_extensions`), checked per request.
- `python`: `entry` names a file exposing `setup(app)`, called once at
  import time of `app.main` (before the SPA fallback route, so it may add
  routes). Such an extension gates itself on its own environment
  variables and registers startup/shutdown handlers itself.

A broken extension is logged and skipped: it must never stop the app
from starting.
"""

import importlib.util
import logging
import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

BUNDLED_DIR = Path(__file__).resolve().parent.parent / "extensions"
KINDS = ("consult_agents", "python")


@dataclass
class Agent:
    id: str
    extension_id: str
    name_ja: str
    name_en: str
    description_ja: str
    description_en: str
    prompt: str


@dataclass
class Extension:
    id: str
    name: str
    kind: str
    path: Path
    description: str = ""
    entry: str = ""
    # python kind only: env vars that must all be set for it to activate,
    # declared in the manifest so the Settings page can show the status.
    required_env: list[str] = field(default_factory=list)
    agents: list[Agent] = field(default_factory=list)

    @property
    def env_ready(self) -> bool:
        return all(os.environ.get(name) for name in self.required_env)


_extensions: dict[str, Extension] = {}


def _extension_dirs() -> list[Path]:
    dirs = [BUNDLED_DIR]
    user_dir = os.environ.get("SKILLGROWTH_EXTENSIONS_DIR")
    if user_dir:
        dirs.append(Path(user_dir))
    return dirs


def _parse_agent(path: Path, extension_id: str) -> Agent:
    text = path.read_text(encoding="utf-8")
    _, front, body = text.split("+++", 2)
    meta = tomllib.loads(front)
    return Agent(
        id=meta["id"],
        extension_id=extension_id,
        name_ja=meta.get("name_ja", meta["id"]),
        name_en=meta.get("name_en", meta["id"]),
        description_ja=meta.get("description_ja", ""),
        description_en=meta.get("description_en", ""),
        prompt=body.strip(),
    )


def _read_extension(path: Path) -> Extension:
    manifest = tomllib.loads((path / "manifest.toml").read_text(encoding="utf-8"))
    kind = manifest["kind"]
    if kind not in KINDS:
        raise ValueError(f"unknown kind {kind!r}")
    ext = Extension(
        id=manifest["id"],
        name=manifest.get("name", manifest["id"]),
        kind=kind,
        path=path,
        description=manifest.get("description", ""),
        entry=manifest.get("entry", ""),
        required_env=list(manifest.get("required_env", [])),
    )
    if kind == "consult_agents":
        ext.agents = [_parse_agent(p, ext.id) for p in sorted((path / "agents").glob("*.md"))]
    return ext


def _run_python_setup(ext: Extension, app) -> None:
    spec = importlib.util.spec_from_file_location(f"skillgrowth_ext_{ext.id.replace('-', '_')}", ext.path / ext.entry)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.setup(app)


def load_extensions(app) -> None:
    _extensions.clear()
    for base in _extension_dirs():
        if not base.is_dir():
            continue
        for path in sorted(p for p in base.iterdir() if (p / "manifest.toml").is_file()):
            try:
                ext = _read_extension(path)
            except Exception:
                logger.exception("Skipping extension at %s: invalid manifest or agent file", path)
                continue
            _extensions[ext.id] = ext

    for ext in _extensions.values():
        if ext.kind != "python":
            continue
        try:
            _run_python_setup(ext, app)
        except Exception:
            logger.exception("Extension %s failed to set up; skipping it", ext.id)


def list_extensions() -> list[Extension]:
    return list(_extensions.values())


def get_extension(extension_id: str) -> Extension | None:
    return _extensions.get(extension_id)


def parse_disabled(value: str) -> set[str]:
    return {part.strip() for part in value.split(",") if part.strip()}


def list_agents(disabled: set[str]) -> list[Agent]:
    return [
        agent
        for ext in _extensions.values()
        if ext.kind == "consult_agents" and ext.id not in disabled
        for agent in ext.agents
    ]


def get_agent(agent_id: str | None) -> Agent | None:
    """Look up an agent regardless of whether its extension is enabled —
    disabling only stops it being offered for new sessions."""
    if not agent_id:
        return None
    for ext in _extensions.values():
        for agent in ext.agents:
            if agent.id == agent_id:
                return agent
    return None
