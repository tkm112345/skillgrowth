import pytest


def _seed(client):
    client.post("/api/skills", json={"name": "Python", "category": "言語"})


def _skill_count(client):
    return len(client.get("/api/skills").json())


@pytest.mark.parametrize(
    "headers",
    [
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},
        {"Origin": "https://evil.example"},
        {"Origin": "null"},
    ],
)
def test_cross_site_bodyless_post_is_rejected(client, headers):
    # The case that was exploitable: reset-all takes no body, so FastAPI's
    # JSON content-type check never runs and a plain cross-site form POST
    # used to wipe every table.
    _seed(client)

    resp = client.post("/api/backup/reset-all", headers=headers)

    assert resp.status_code == 403
    assert _skill_count(client) == 1


def test_cross_site_multipart_upload_is_rejected(client):
    resp = client.post(
        "/api/skills/import-csv",
        files={"file": ("skills.csv", b"name,category\nRust,lang\n", "text/csv")},
        headers={"Sec-Fetch-Site": "cross-site"},
    )

    assert resp.status_code == 403
    assert _skill_count(client) == 0


@pytest.mark.parametrize(
    "headers",
    [
        {"Sec-Fetch-Site": "same-origin"},
        {"Sec-Fetch-Site": "none"},  # typed into the address bar / bookmark
        {"Origin": "http://testserver"},  # older browser, same origin
        {},  # curl, MCP clients, scripts
    ],
)
def test_same_origin_and_non_browser_requests_still_work(client, headers):
    _seed(client)

    resp = client.post("/api/backup/reset-all", headers=headers)

    assert resp.status_code == 200
    assert _skill_count(client) == 0


def test_sec_fetch_site_wins_over_origin(client):
    # Vite's dev proxy keeps the browser's Origin; Sec-Fetch-Site is what
    # the browser itself decided, so it is the one that counts.
    resp = client.post(
        "/api/skills",
        json={"name": "Go", "category": "言語"},
        headers={"Sec-Fetch-Site": "same-origin", "Origin": "http://localhost:5173"},
    )

    assert resp.status_code == 200


def test_cross_site_get_is_not_blocked(client):
    resp = client.get("/api/skills", headers={"Sec-Fetch-Site": "cross-site"})

    assert resp.status_code == 200


def test_security_headers_on_api_and_rejected_responses(client):
    for resp in (
        client.get("/api/health"),
        client.post("/api/backup/reset-all", headers={"Sec-Fetch-Site": "cross-site"}),
    ):
        assert resp.headers["X-Content-Type-Options"] == "nosniff"
        assert resp.headers["X-Frame-Options"] == "DENY"
        assert resp.headers["Referrer-Policy"] == "same-origin"
