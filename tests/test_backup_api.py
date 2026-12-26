from sqlmodel import Session, select

from app.models import EvidenceEntry, Skill, SkillLink


def test_export_backup_returns_all_sections_when_empty(client):
    resp = client.get("/api/backup/export")
    assert resp.status_code == 200
    body = resp.json()
    assert "exported_at" in body
    for key in [
        "evidence",
        "skills",
        "skill_links",
        "career_goals",
        "career_goal_history",
        "career_vision",
        "personal_values",
        "reflection_log",
        "education",
        "employment",
        "projects",
        "learning_activities",
        "planned_certifications",
        "external_links",
        "bookmarks",
        "resume_exports",
        "resume_templates",
        "resume_md_templates",
        "portfolio_items",
        "portfolio_links",
        "portfolio_files",
        "self_prs",
        "self_feedback",
        "consult_sessions",
        "consult_messages",
        "personal_info",
        "rirekisho_templates",
    ]:
        assert body[key] == []

    # Not in the loop above: a fresh install has 5 seeded default types,
    # not zero.
    assert len(body["activity_types"]) == 5
    assert sum(1 for t in body["activity_types"] if t["is_protected"]) == 1


def test_export_backup_includes_created_records(client):
    client.post("/api/skills", json={"name": "Python", "category": "技術"})
    client.post("/api/profile/links", json={"label": "GitHub", "url": "https://github.com/example"})

    resp = client.get("/api/backup/export")
    body = resp.json()
    assert len(body["skills"]) == 1
    assert body["skills"][0]["name"] == "Python"
    assert len(body["external_links"]) == 1


def test_export_backup_includes_planned_certifications_and_bookmarks(client):
    client.post("/api/planned-certifications", json={"title": "AWS SAA", "status": "planned"})
    client.post("/api/bookmarks", json={"url": "https://zenn.dev/example", "title": "Example"})

    body = client.get("/api/backup/export").json()
    assert len(body["planned_certifications"]) == 1
    assert body["planned_certifications"][0]["title"] == "AWS SAA"
    assert len(body["bookmarks"]) == 1
    assert body["bookmarks"][0]["title"] == "Example"


def test_import_round_trip_restores_planned_certifications_and_bookmarks(client):
    client.post("/api/planned-certifications", json={"title": "AWS SAA", "status": "planned"})
    client.post("/api/bookmarks", json={"url": "https://zenn.dev/example", "title": "Example"})
    exported = client.get("/api/backup/export").json()

    resp = client.post("/api/backup/import", json=exported)
    assert resp.status_code == 200
    assert resp.json()["planned_certifications"] == 1
    assert resp.json()["bookmarks"] == 1

    assert len(client.get("/api/planned-certifications").json()) == 2
    assert len(client.get("/api/bookmarks").json()) == 2


def test_export_backup_includes_custom_activity_types(client):
    client.post("/api/learning/types", json={"label": "Side project"})

    body = client.get("/api/backup/export").json()
    assert "Side project" in [t["label"] for t in body["activity_types"]]


def test_import_activity_types_dedupes_default_labels(client):
    export = client.get("/api/backup/export").json()

    resp = client.post("/api/backup/import", json=export)
    assert resp.status_code == 200
    assert resp.json()["activity_types"] == 0

    types = client.get("/api/learning/types").json()
    assert len(types) == 5


def test_import_restores_deleted_custom_type(client):
    created = client.post("/api/learning/types", json={"label": "Side project"}).json()
    export = client.get("/api/backup/export").json()
    client.delete(f"/api/learning/types/{created['id']}")

    resp = client.post("/api/backup/import", json=export)
    assert resp.status_code == 200
    assert resp.json()["activity_types"] == 1

    labels = [t["label"] for t in client.get("/api/learning/types").json()]
    assert "Side project" in labels


def test_export_backup_does_not_include_settings(client):
    resp = client.get("/api/backup/export")
    assert "settings" not in resp.json()


def test_import_round_trip_preserves_data_and_links(client):
    client.post("/api/skills", json={"name": "Python", "category": "技術"})
    exported = client.get("/api/backup/export").json()

    imported = client.post("/api/backup/import", json=exported)
    assert imported.status_code == 200
    assert imported.json()["skills"] == 1

    skills = client.get("/api/skills").json()
    assert len(skills) == 2
    assert sorted(s["name"] for s in skills) == ["Python", "Python"]


def test_import_remaps_employment_and_evidence_foreign_keys(client):
    payload = {
        "evidence": [
            {
                "id": "old-ev-1",
                "source_type": "employment",
                "raw_input": "Worked at Acme",
                "file_path": None,
                "created_at": "2025-01-01T00:00:00+00:00",
            }
        ],
        "skills": [],
        "skill_links": [],
        "career_goals": [],
        "education": [],
        "employment": [
            {
                "id": "old-emp-1",
                "company": "Acme",
                "department": "",
                "role": "Engineer",
                "start_date": "2020-01-01",
                "end_date": None,
                "evidence_id": "old-ev-1",
            }
        ],
        "projects": [
            {
                "id": "old-proj-1",
                "employment_id": "old-emp-1",
                "title": "Widget launch",
                "role": "Lead",
                "start_date": None,
                "end_date": None,
                "description": "",
                "evidence_id": None,
            }
        ],
        "learning_activities": [],
        "external_links": [],
        "resume_exports": [],
    }

    resp = client.post("/api/backup/import", json=payload)
    assert resp.status_code == 200
    assert resp.json() == {
        "evidence": 1,
        "skills": 0,
        "skill_links": 0,
        "employment": 1,
        "education": 0,
        "projects": 1,
        "activity_types": 0,
        "learning_activities": 0,
        "planned_certifications": 0,
        "external_links": 0,
        "bookmarks": 0,
        "career_goals": 0,
        "career_goal_history": 0,
        "reflection_log": 0,
        "career_vision": 0,
        "personal_values": 0,
        "resume_exports": 0,
        "resume_templates": 0,
        "resume_md_templates": 0,
        "portfolio_items": 0,
        "portfolio_links": 0,
        "portfolio_files": 0,
        "self_prs": 0,
        "self_feedback": 0,
        "consult_sessions": 0,
        "consult_messages": 0,
        "personal_info": 0,
        "rirekisho_templates": 0,
    }

    employment = client.get("/api/profile/employment").json()
    projects = client.get("/api/profile/projects").json()
    assert employment[0]["company"] == "Acme"
    assert projects[0]["employment_id"] == employment[0]["id"]  # remapped, not the old id
    assert employment[0]["evidence_id"] is not None
    assert employment[0]["evidence_id"] != "old-ev-1"  # remapped, not the old id


def test_import_skips_career_goal_outside_the_fixed_horizon_set(client):
    """Same invariant app/routers/goals.py::update_goal enforces for the
    live API — a backup containing a bogus horizon (hand-edited, or from a
    version of the app with a different HORIZONS set) must not restore it
    as a permanent, nothing-ever-displays-it orphan row."""
    payload = {
        "career_goals": [
            {"horizon": "not-a-real-horizon", "description": "x"},
            {"horizon": "this_year", "description": "AWS認定を取る"},
        ],
    }

    resp = client.post("/api/backup/import", json=payload)
    assert resp.status_code == 200
    assert resp.json()["career_goals"] == 1

    goals = {g["horizon"]: g for g in client.get("/api/goals").json()}
    assert goals["this_year"]["description"] == "AWS認定を取る"
    assert set(goals.keys()) == {"this_year", "5_years", "10_years"}


def test_import_drops_portfolio_link_to_a_non_standalone_project(client):
    """app/routers/portfolio.py::_validate_project_id rejects linking a
    portfolio item to a project that's tied to an employer — a backup
    restore must honor the same invariant rather than silently restoring a
    row the live API would never let you create."""
    payload = {
        "employment": [
            {
                "id": "old-emp-1",
                "company": "Acme",
                "department": "",
                "role": "Engineer",
                "start_date": None,
                "end_date": None,
                "evidence_id": None,
            }
        ],
        "projects": [
            {
                "id": "old-proj-1",
                "employment_id": "old-emp-1",
                "title": "Widget launch",
                "role": "Lead",
                "start_date": None,
                "end_date": None,
                "description": "",
                "evidence_id": None,
            }
        ],
        "portfolio_items": [
            {
                "id": "old-item-1",
                "title": "Widget",
                "description": "",
                "project_id": "old-proj-1",
                "created_at": "2025-01-01T00:00:00+00:00",
            }
        ],
    }

    resp = client.post("/api/backup/import", json=payload)
    assert resp.status_code == 200
    assert resp.json()["portfolio_items"] == 1

    items = client.get("/api/portfolio").json()
    assert len(items) == 1
    assert items[0]["project_id"] is None


def test_import_career_goal_fills_only_when_empty(client):
    client.put("/api/goals/this_year", json={"horizon": "this_year", "description": "既に書いた目標"})

    payload = {
        "evidence": [],
        "skills": [],
        "skill_links": [],
        "education": [],
        "employment": [],
        "projects": [],
        "learning_activities": [],
        "external_links": [],
        "resume_exports": [],
        "career_goals": [
            {"horizon": "this_year", "description": "サンプルの目標"},
            {"horizon": "5_years", "description": "サンプルの5年後目標"},
        ],
    }
    resp = client.post("/api/backup/import", json=payload)
    assert resp.status_code == 200
    assert resp.json()["career_goals"] == 1  # only 5_years was empty and got filled

    goals = {g["horizon"]: g["description"] for g in client.get("/api/goals").json()}
    assert goals["this_year"] == "既に書いた目標"  # not overwritten
    assert goals["5_years"] == "サンプルの5年後目標"


def test_import_career_vision_fills_only_when_empty(client):
    client.put("/api/vision", json={"content": "既に書いたビジョン"})

    payload = {
        "evidence": [],
        "skills": [],
        "skill_links": [],
        "education": [],
        "employment": [],
        "projects": [],
        "learning_activities": [],
        "external_links": [],
        "resume_exports": [],
        "career_vision": [{"content": "サンプルのビジョン"}],
    }
    resp = client.post("/api/backup/import", json=payload)
    assert resp.status_code == 200
    assert resp.json()["career_vision"] == 0  # already had content, so nothing was filled
    assert client.get("/api/vision").json()["content"] == "既に書いたビジョン"


def test_load_sample_data_populates_expected_counts(client):
    resp = client.post("/api/backup/load-sample")
    assert resp.status_code == 200
    body = resp.json()
    assert body["evidence"] == 16
    assert body["skills"] == 17
    assert body["employment"] == 2
    assert body["career_goals"] == 3
    assert body["career_vision"] == 1
    assert body["projects"] == 4
    assert body["self_prs"] == 1

    skills = client.get("/api/skills").json()
    assert any(s["name"] == "Python" for s in skills)


def test_reset_sample_removes_only_sample_rows(client):
    client.post("/api/skills", json={"name": "MyRealSkill", "category": "技術"})
    client.post("/api/backup/load-sample")

    resp = client.post("/api/backup/reset-sample")
    assert resp.status_code == 200

    skills = client.get("/api/skills").json()
    assert [s["name"] for s in skills] == ["MyRealSkill"]
    assert client.get("/api/evidence").json() == []
    assert client.get("/api/profile/employment").json() == []

    goals = {g["horizon"]: g["description"] for g in client.get("/api/goals").json()}
    assert all(desc == "" for desc in goals.values())


def _dangling_skill_links(engine) -> list:
    with Session(engine) as s:
        skill_ids = set(s.exec(select(Skill.id)).all())
        evidence_ids = set(s.exec(select(EvidenceEntry.id)).all())
        return [
            link
            for link in s.exec(select(SkillLink)).all()
            if link.skill_id not in skill_ids or link.evidence_id not in evidence_ids
        ]


def test_reset_sample_removes_user_links_to_sample_skills(client, engine):
    client.post("/api/backup/load-sample")
    project = client.post("/api/profile/projects", json={"title": "Real project"}).json()["project"]
    client.post("/api/resume-import/link-skill", json={"project_id": project["id"], "name": "Python"})

    client.post("/api/backup/reset-sample")

    assert _dangling_skill_links(engine) == []
    assert client.get("/api/profile/projects").json()[0]["title"] == "Real project"


def test_reset_sample_removes_user_skill_links_on_sample_evidence(client, engine):
    client.post("/api/backup/load-sample")
    sample_project = client.get("/api/profile/projects").json()[0]
    client.post("/api/resume-import/link-skill", json={"project_id": sample_project["id"], "name": "MyRealSkill"})

    client.post("/api/backup/reset-sample")

    assert _dangling_skill_links(engine) == []
    assert [s["name"] for s in client.get("/api/skills").json()] == ["MyRealSkill"]


def test_reset_sample_does_not_touch_goal_user_already_wrote(client):
    client.put("/api/goals/this_year", json={"horizon": "this_year", "description": "自分の目標"})
    client.post("/api/backup/load-sample")

    client.post("/api/backup/reset-sample")

    goals = {g["horizon"]: g["description"] for g in client.get("/api/goals").json()}
    assert goals["this_year"] == "自分の目標"  # this_year was never filled by sample, so untouched
    assert goals["5_years"] == ""


def test_reset_sample_is_idempotent(client):
    client.post("/api/backup/load-sample")
    client.post("/api/backup/reset-sample")

    resp = client.post("/api/backup/reset-sample")
    assert resp.status_code == 200
    assert client.get("/api/skills").json() == []


def test_sample_skills_and_evidence_are_flagged_is_sample(client):
    client.post("/api/skills", json={"name": "MyRealSkill", "category": "技術"})
    client.post("/api/backup/load-sample")

    skills = client.get("/api/skills").json()
    by_name = {s["name"]: s["is_sample"] for s in skills}
    assert by_name["MyRealSkill"] is False
    assert by_name["Python"] is True

    evidence = client.get("/api/evidence").json()
    assert evidence  # sample data always adds at least one evidence row
    assert all(e["is_sample"] for e in evidence)

    client.post("/api/backup/reset-sample")
    skills = client.get("/api/skills").json()
    assert [s["name"] for s in skills] == ["MyRealSkill"]
    assert skills[0]["is_sample"] is False


def test_reset_all_wipes_everything_including_settings(client):
    client.post("/api/skills", json={"name": "MyRealSkill", "category": "技術"})
    client.post("/api/backup/load-sample")
    client.put(
        "/api/settings",
        json={
            "openai_base_url": "https://api.openai.com/v1",
            "openai_api_key": "sk-should-be-erased",
            "llm_model": "gpt-4o",
            "llm_vision_model": "gpt-4o",
        },
    )

    resp = client.post("/api/backup/reset-all")
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}

    assert client.get("/api/skills").json() == []
    assert client.get("/api/evidence").json() == []
    assert client.get("/api/profile/employment").json() == []

    settings = client.get("/api/settings").json()
    assert settings["openai_api_key"] == ""  # cleared, not the masked placeholder
    assert settings["llm_model"] == ""  # back to the model's fresh-install default (unconfigured)

    # the 5 default activity types are re-seeded, same as a fresh install
    types = client.get("/api/learning/types").json()
    assert len(types) == 5


def test_reset_all_removes_personal_info_photo_and_evidence_image_files(client):
    from app.db import PERSONAL_INFO_DIR, UPLOAD_DIR

    client.post("/api/personal-info/photo", files={"file": ("photo.jpg", b"fake-image-bytes", "image/jpeg")})
    client.post(
        "/api/evidence/image",
        files={"file": ("cert.png", b"fake-image-bytes", "image/png")},
        data={"source_type": "certification"},
    )

    client.post("/api/backup/reset-all")

    assert [f for f in PERSONAL_INFO_DIR.iterdir() if f.is_file()] == []
    assert [f for f in UPLOAD_DIR.iterdir() if f.is_file() and not f.name.startswith(".")] == []


def test_reset_all_leaves_search_index_working(client):
    # drop_all/create_all inside reset-all drops the search_index triggers
    # along with the tables they're attached to (SQLite auto-drops a
    # table's triggers when the table is dropped) — reset-all must recreate
    # them, or search silently stops updating after a reset.
    client.post("/api/skills", json={"name": "StaleSkill", "category": "技術"})
    client.post("/api/backup/reset-all")

    assert client.get("/api/search", params={"q": "StaleSkill"}).json() == []

    client.post("/api/skills", json={"name": "FreshSkill", "category": "技術"})
    results = client.get("/api/search", params={"q": "FreshSkill"}).json()
    assert len(results) == 1
    assert results[0]["entity_type"] == "skill"
