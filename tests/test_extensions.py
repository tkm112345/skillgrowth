import importlib.util
import os
from pathlib import Path

import pytest
from sqlmodel import Session, create_engine, select, text
from sqlmodel.pool import StaticPool

from app import db as db_module
from app import extensions
from app.models import EvidenceEntry, Settings

SLACK_PLUGIN = Path(__file__).resolve().parent.parent / "extensions" / "slack-socket" / "plugin.py"


def _write_agents_extension(base: Path, ext_id: str, agent_id: str, prompt: str) -> None:
    (base / ext_id / "agents").mkdir(parents=True)
    (base / ext_id / "manifest.toml").write_text(f'id = "{ext_id}"\nkind = "consult_agents"\n')
    (base / ext_id / "agents" / f"{agent_id}.md").write_text(
        f'+++\nid = "{agent_id}"\nname_ja = "日本語名"\nname_en = "English name"\n+++\n{prompt}\n'
    )


@pytest.fixture
def restore_extensions():
    # load_extensions mutates module state that the app (imported once per
    # test session) also reads; put the bundled set back afterwards.
    yield
    # Runs before monkeypatch's own teardown, so drop the override dir here.
    os.environ.pop("SKILLGROWTH_EXTENSIONS_DIR", None)
    from app.main import app

    extensions.load_extensions(app)


def test_bundled_extensions_are_loaded(client):
    ids = {e["id"]: e for e in client.get("/api/extensions").json()}
    assert ids["consult-agents-default"]["enabled"] is True
    assert ids["consult-agents-default"]["toggleable"] is True
    # Not configured in the test environment, so reported as inactive.
    assert ids["slack-socket"]["enabled"] is False
    assert ids["slack-socket"]["toggleable"] is False

    agent_ids = {a["id"] for a in client.get("/api/extensions/agents").json()}
    assert {"tech-lead-mentor", "job-change-advisor"} <= agent_ids


def test_user_dir_overrides_bundled_and_broken_manifest_is_skipped(tmp_path, monkeypatch, restore_extensions):
    _write_agents_extension(tmp_path, "consult-agents-default", "only-agent", "override persona")
    (tmp_path / "broken").mkdir()
    (tmp_path / "broken" / "manifest.toml").write_text("this is = = not toml")
    monkeypatch.setenv("SKILLGROWTH_EXTENSIONS_DIR", str(tmp_path))

    extensions.load_extensions(app=None)

    assert {e.id for e in extensions.list_extensions()} == {"consult-agents-default", "slack-socket"}
    assert [a.id for a in extensions.list_agents(set())] == ["only-agent"]
    assert extensions.get_agent("only-agent").prompt == "override persona"


def test_disabling_extension_hides_its_agents_and_rejects_new_sessions(client):
    resp = client.put("/api/extensions/consult-agents-default", json={"enabled": False})
    assert resp.status_code == 200
    assert resp.json()["enabled"] is False
    assert client.get("/api/extensions/agents").json() == []

    resp = client.post("/api/consult/sessions", json={"agent_id": "tech-lead-mentor"})
    assert resp.status_code == 400

    client.put("/api/extensions/consult-agents-default", json={"enabled": True})
    assert client.get("/api/extensions/agents").json() != []


def test_python_extension_cannot_be_toggled_from_ui(client):
    assert client.put("/api/extensions/slack-socket", json={"enabled": True}).status_code == 400
    assert client.put("/api/extensions/nope", json={"enabled": True}).status_code == 404


def test_consult_uses_agent_persona_and_falls_back_for_unknown_id(client, session, monkeypatch):
    from app import llm

    seen = []
    monkeypatch.setattr(llm, "career_consult_reply", lambda *a, persona=None, **k: seen.append(persona) or "ok")

    created = client.post("/api/consult/sessions", json={"agent_id": "tech-lead-mentor"}).json()
    assert created["agent_id"] == "tech-lead-mentor"
    client.post(f"/api/consult/sessions/{created['id']}/messages", json={"content": "hi"})
    assert seen[-1] == extensions.get_agent("tech-lead-mentor").prompt

    # An id whose extension was later uninstalled: the built-in persona.
    session.exec(text(f"UPDATE consultsession SET agent_id = 'gone' WHERE id = '{created['id']}'"))
    session.commit()
    client.post(f"/api/consult/sessions/{created['id']}/messages", json={"content": "again"})
    assert seen[-1] is None


def test_career_consult_reply_swaps_only_the_persona(monkeypatch):
    from app import llm

    captured = {}

    class FakeResp:
        choices = [type("C", (), {"message": type("M", (), {"content": "ok"})()})()]

    monkeypatch.setattr(llm, "_complete", lambda settings, **kw: captured.update(kw) or FakeResp())
    llm.career_consult_reply([], "career data here", "en", Settings(), persona="CUSTOM PERSONA")

    system = captured["messages"][0]["content"]
    assert system.startswith("CUSTOM PERSONA")
    assert "経験豊富なキャリアコンサルタント" not in system
    assert "career data here" in system


def _load_slack_plugin():
    spec = importlib.util.spec_from_file_location("slack_plugin_under_test", SLACK_PLUGIN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _dm(user="U1", ts="1700000000.000100", **extra):
    return {
        "team_id": "T1",
        "event": {
            "type": "message",
            "channel_type": "im",
            "channel": "D1",
            "user": user,
            "text": "Shipped the release",
            "ts": ts,
            **extra,
        },
    }


def test_slack_records_only_own_plain_dms_once(engine, session):
    plugin = _load_slack_plugin()

    entry = plugin.record_message(_dm(), "U1", engine)
    assert entry.source_type == "checkin"
    assert entry.raw_input == "Shipped the release"

    # A retried delivery of the same event must not file a duplicate.
    assert plugin.record_message(_dm(), "U1", engine).id == entry.id

    assert plugin.record_message(_dm(user="U2"), "U1", engine) is None
    assert plugin.record_message(_dm(bot_id="B1"), "U1", engine) is None
    assert plugin.record_message(_dm(subtype="message_changed"), "U1", engine) is None
    assert plugin.record_message({"event": {**_dm()["event"], "channel_type": "channel"}}, "U1", engine) is None

    assert len(session.exec(select(EvidenceEntry)).all()) == 1


def test_slack_setup_is_a_no_op_without_env(monkeypatch):
    monkeypatch.delenv("SKILLGROWTH_SLACK_APP_TOKEN", raising=False)
    plugin = _load_slack_plugin()
    # Passing None as the app would raise if setup tried to register anything.
    plugin.setup(None)


def test_slack_setup_registers_startup_and_shutdown_handlers(monkeypatch):
    from fastapi import FastAPI

    monkeypatch.setenv("SKILLGROWTH_SLACK_APP_TOKEN", "xapp-test")
    monkeypatch.setenv("SKILLGROWTH_SLACK_USER_ID", "U1")
    app = FastAPI()
    _load_slack_plugin().setup(app)  # constructing the client doesn't connect
    assert len(app.router.on_startup) == 1
    assert len(app.router.on_shutdown) == 1


def test_init_db_adds_new_columns_to_existing_tables(monkeypatch):
    old = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    with old.connect() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE consultsession (id TEXT PRIMARY KEY, title TEXT, created_at TIMESTAMP, updated_at TIMESTAMP)"
        )
        conn.exec_driver_sql(
            "CREATE TABLE settings (id INTEGER PRIMARY KEY, openai_base_url TEXT, openai_api_key TEXT,"
            " llm_model TEXT, llm_vision_model TEXT)"
        )
        conn.exec_driver_sql("INSERT INTO settings VALUES (1, '', '', '', '')")
        conn.commit()
    monkeypatch.setattr(db_module, "engine", old)

    db_module.init_db()

    with Session(old) as s:
        assert s.get(Settings, 1).disabled_extensions == ""
        s.exec(text("INSERT INTO consultsession (id, title, agent_id) VALUES ('x', '', 'tech-lead-mentor')"))
