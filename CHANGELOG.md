# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
The current version lives in the `VERSION` file. See `CLAUDE.md` for the
process this file follows (English only, updated as part of the same
commit as the change, moved into a dated section when a release is cut).

## [Unreleased]

### Added

- Sort the Skills table by clicking a column header (Skill, Category,
  Proficiency, Experience, Activity, First seen, Last seen). Skills with
  no proficiency or experience set collect at one end. (#109)

### Fixed

- Cancelling or closing a confirmation dialog no longer leaves an
  unhandled promise rejection in the browser console. (#113)
- Cancelling or closing the "type RESET" prompt of Reset all data no
  longer does either. (#125)

### Security

- Every upload endpoint now rejects files over 10MB before storing
  anything. The skills CSV import, resume/Markdown/rirekisho template
  uploads and the personal-info photo upload previously had no size
  limit. (#121)

## [0.8.2] - 2026-12-31

### Added

- Simplified Chinese (zh-CN) UI translation, picked automatically for zh-CN/zh-SG/zh-Hans browsers.
- Career Consult: a "Download as Markdown" button saves a conversation
  (title, then each message with its sender and time) as a `.md` file.
- Filter bookmarks by title, URL or memo as you type.
- Export skill names and categories from the Skills page as a CSV file
  that can be imported into another skillgrowth instance. Cells that a
  spreadsheet would read as a formula (starting with `=`, `+`, `-`, `@`)
  are prefixed with an apostrophe, which import strips again.
- Pull requests now run GitHub's
  [dependency review](https://github.com/actions/dependency-review-action),
  which fails the PR if it adds or upgrades a dependency with a known
  vulnerability. An empty `.github/CODEOWNERS` is added as a placeholder.

### Changed

- Add unit tests for API error and extraction warning toasts, including
  the Settings link.

### Fixed

- If a skills CSV contains invalid UTF-8, the import error now explains
  how to save the file as CSV UTF-8 in Excel.

### Security

- Bump `minimatch` 11.x, used only by ESLint at development time, to
  11.0.25 for
  [GHSA-p9q2-3w37-w9wr](https://github.com/advisories/GHSA-p9q2-3w37-w9wr)
  (CPU denial of service on crafted patterns). It is not part of the
  built app or the Docker image.

## [0.8.1] - 2026-12-27

### Security

- The LLM API key is now encrypted in the database (`enc:v1:` + Fernet).
  The key comes from `SKILLGROWTH_SECRET_KEY` or, by default,
  `data/secret.key`, generated on first use. An existing plaintext key is
  encrypted automatically at startup; nothing to do on upgrade. Adds the
  `cryptography` dependency.
- Every response now carries a Content-Security-Policy: scripts, images
  and fetches only from the app's own origin. `/docs` and `/redoc` are
  exempt so FastAPI's API reference keeps working.
- Python dependencies are hash-pinned. Edit `requirements.in` /
  `requirements-dev.in` and run `make lock` to regenerate
  `requirements.txt` / `requirements-dev.txt`.
- CI workflows no longer keep the checkout token on disk
  (`persist-credentials: false`) and default to no permissions at the
  workflow level.

### Changed

- Skills: the Experience header no longer wraps, and the Proficiency
  column no longer cuts off. The level's description now appears on hover.
- Skill Network: labels break between words instead of mid-word, and sit
  below their node.
- `docs/ROADMAP.md` no longer points to a private issue tracker.
- README: the feature list is regrouped by what you do (record, see where
  you stand, plan, produce documents, run it your way), one line per
  feature, with the details left to `docs/FEATURES.md`.
- README demo GIF re-recorded from the current UI (233 KB, down from 4 MB).
- `docs/ROADMAP.md`: "Docs match reality" is now checked; all five
  required items for 1.0 are met.

- Resume Import's subtitle and file button now say PDF is accepted too
  (it has been since 0.5.0; only the label still said `.docx`).
- The Word template hint on the Resume page no longer calls the Markdown
  template card "above" — it sits below.
- README screenshots retaken from the current UI.
- `docs/ROADMAP.md` re-checked against 0.8.0: the core-loop item is now
  met (no new page or nav item since 0.5.0), and the docs audit result
  and its remaining gap (the demo GIF) are recorded.
- `docs/ARCHITECTURE.md` points to FastAPI's `/docs` as the full API
  reference.
- `CHANGELOG.md`'s version compare links, which stopped at 0.2.3, now
  cover every release through 0.8.0.
- `docs/ARCHITECTURE.md` read line by line against the code: the ER
  diagram gains the fields and tables it was missing (`Project` dates,
  `SelfPR`, `SampleDataRecord`, the legacy `ReflectionLog`, ...), the
  extraction sequence shows the commit-first / `extraction_error` flow,
  and stale details are corrected (`mcp` pin, MCP tool list, reset-all's
  upload directories, the four `select_only` tables, the route list, the
  SPA fallback's path check).
- README (English and Japanese): the opening now says in one line what
  the app does, followed by three bullets (log, extract, generate), with
  more badges (CodeQL, Docker image, self-hosted, LLM, PWA, UI languages,
  stack). The terminology note moved below the demo.
- Routine Dependabot dependency bumps (sqlmodel, openai, marked, vitest,
  eslint-plugin-vue, codeql-action).

## [0.8.0] - 2026-12-27

### Added

- Dashboard: a **Getting started** card (import a resume, try the sample
  data, set up an LLM) while there are no skills yet.
- Rirekisho: **Use the sample template** adds a bundled template, so a
  rirekisho can be generated without authoring a tagged `.docx` first
  (`POST /api/rirekisho-templates/sample`).
- Skills: the edit dialog has a **Projects used** picker, so the projects a
  skill's experience years are computed from can be fixed after the fact
  (`GET`/`PUT /api/skills/{id}/projects`).
- Activity: **Delete entry** removes a standalone feed entry (a quick update,
  a certificate image, or the text left after deleting an activity) for
  good, after a confirmation — the one explicit exception to the
  append-only log (`DELETE /api/evidence/{id}`). Previously such an entry
  could never be removed from the UI.
- Activity: **Change date** moves an entry to when it actually happened
  (`PATCH /api/evidence/{id}`).
- A Japanese README (`README.ja.md`), linked from the top of `README.md`.
- Extensions: add-on folders under `extensions/` (plus an optional
  `SKILLGROWTH_EXTENSIONS_DIR`) that extend the backend without editing
  the app's code, listed on a new Settings → Extensions tab
  (`GET /api/extensions`, `PUT /api/extensions/{id}`). Two kinds ship:
  - Consult agent packs: Career Consult can now start a conversation with
    an agent persona (`agent_id` on `POST /api/consult/sessions`,
    `GET /api/extensions/agents`). The bundled pack adds a tech lead
    mentor and a job change advisor; packs can be switched off from
    Settings. Adds `ConsultSession.agent_id` and
    `Settings.disabled_extensions`, migrated in place on existing installs.
  - Slack (Socket Mode): with `SKILLGROWTH_SLACK_APP_TOKEN` and
    `SKILLGROWTH_SLACK_USER_ID` set, direct messages you send to your
    Slack app are saved as Quick update check-ins. Adds the `slack_sdk`
    dependency.

- Offline queue for the PWA: a check-in, new activity, or new bookmark
  submitted while the server is unreachable is saved on the device and
  sent automatically once it's reachable again, with a "N waiting to
  send" button in the top bar. Each entry keeps the time it was written.
  `POST /api/evidence/text`, `POST /api/learning` and `POST /api/bookmarks`
  accept two new optional fields for this: a client-generated `id`, which
  makes a resend idempotent, and `captured_at`. The README gains a short
  "Using it from your phone" section, and `docker-compose.yml` an
  optional `caddy` service (off by default; `make up-https` starts it,
  `make up` goes back to plain HTTP)
  that serves the app over HTTPS on your home network with its own local
  certificate authority, so no domain is needed.

- Years of experience per skill, shown in a new "Experience" column on
  the Skills page and next to each skill in a generated resume's "Skills"
  section (e.g. `Python (6 yrs)`). Derived from the dated projects and
  employments the skill is linked to, with overlapping periods counted
  once — not self-reported and not the skill's first-seen date. Skills
  with no dated project/employment link show no figure.

### Changed

- README (English and Japanese): an **Upgrading** section — back up the
  data folder, pull, restart; schema additions apply automatically.
- `docker-compose.yml` explains how to bind the port to localhost only.
- Form dialogs all have a Cancel button next to the primary one.
- The UI language now starts from the browser's language (Japanese if it
  is Japanese) until you choose one in Settings, instead of always English.
- Sidebar nav text is slightly larger (15px) with a little more vertical
  spacing between rows, and the icon and name at the top of the sidebar
  now link back to the Dashboard.
- `docker-compose.yml` now passes `SKILLGROWTH_BASIC_AUTH_USER`/`_PASS`
  through to the container, so the optional Basic Auth gate can be turned
  on by setting them in a `.env` file. Unset, the app stays
  unauthenticated as before.
- Routine Dependabot dependency bumps (ruff, sqlmodel, pymupdf, openai,
  python-multipart, eslint, marked, vue-i18n, jsdom, docker/login-action,
  actions/setup-node, codeql-action, node build image digest,
  postcss-selector-parser).
- New app icon (favicon, sidebar brand mark, PWA/home-screen icons),
  replacing the Vite template's default lightning bolt: a 3D-rendered
  blue sphere with points of light spiralling upward around it.
  `favicon.svg` is now `favicon.png`, and iOS gets a dedicated opaque
  `apple-touch-icon.png`.

### Fixed

- The skill network's display settings, the Activity month jump, the
  consult agent picker and the language picker had no accessible name for
  screen readers.
- Creating a quick update, learning activity, certificate image or
  education/employment/project while the LLM was unreachable returned an
  error although the record had been saved, so retrying filed it twice; for
  profile rows and learning activities the row itself was never created and
  an orphan feed entry was left behind. The record is now saved and the
  response carries `extraction_error`, shown as a warning.
- "Today" defaulted to the UTC date (the previous day before 09:00 in Japan)
  in Self Feedback, certificate promotion and certificate expiry checks.
- Submit buttons in Profile, Skills, Certifications, Bookmarks and Portfolio
  could be clicked again while saving, filing duplicates.
- Leaving a required field empty silently did nothing; it now says so.
- Removing the rirekisho photo asked for no confirmation.
- Leftover old or English screen names in help texts ("AI Integration",
  "Settings画面", "Activityページ", "Visionへ", "Portfolioは").
- Generating a resume, Markdown resume or rirekisho from a template with a
  non-ASCII name (e.g. Japanese) failed with a 500 error.
- Element Plus' own texts (dialog buttons, empty tables, date pickers)
  stayed in English with the UI set to Japanese.
- The page's `lang` attribute stayed `en` in Japanese, and dialogs with a
  fixed width ran off the screen on phones.
- The rirekisho tag hint on the Resume page failed to render (an unescaped
  `{{ tag }}` broke the translation message).
- The Activity feed showed certification/learning entries as one run-on
  line with the internal type key (`種別: certification タイトル: …`); they
  now show the type's name and the title, and line breaks are kept.
- LLM failures surfaced the raw English server error; they now say the LLM
  couldn't be reached, in the UI language, with a link to Settings.
- Activity: the "jump to month" list and its counts cut months in UTC
  while the feed's headings use your local time, so (in Japan) anything
  recorded between midnight and 9 a.m. on the 1st sat under one month's
  heading but was counted in, and only reachable from, the previous month.
  Both now use the browser's time zone.
- Certifications registered from Resume Import showed up in the Activity
  log under the month they were imported rather than the month on the
  certification. They are now filed under their own date (undated ones
  still go under the import month).
- Removing sample data (Settings → Backup) left behind skill links from
  your own entries to the deleted sample skills (e.g. a quick update that
  mentioned "Python" while the sample was loaded), pointing at skills that
  no longer exist. They are now removed along with the sample data.
- With the optional Basic Auth gate enabled, entering a username or
  password containing non-ASCII characters (e.g. typed with a Japanese
  IME still on) crashed the request with a 500 Internal Server Error
  instead of rejecting it with 401 and prompting again.
- Skill Network legend colors didn't match the nodes (it fell back to
  ECharts' default palette). Each entry now uses its nodes' shape and
  color; Skill is a neutral circle since skill nodes vary by category.
- The Markdown template's file button on the Resume page said
  "Choose .docx file"; it now says "Choose .md file".
- Reworded an awkward, unfinished sentence in the Japanese "Why this
  exists" text on the Concept page.

### Security
- A page on another site could make your browser send a state-changing
  request to your instance — most seriously `POST /api/backup/reset-all`,
  which needs no body and so wiped every table from a plain cross-site
  form — even with the Basic Auth gate on, since browsers attach cached
  credentials. Cross-site POST/PUT/PATCH/DELETE requests are now rejected
  with 403 (`Sec-Fetch-Site`, falling back to `Origin`); curl, MCP clients
  and other non-browser callers are unaffected. Responses also carry
  `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` and
  `Referrer-Policy: same-origin`.
- Ran `npm audit fix` on the frontend lockfile to clear every high/critical
  advisory at once (vite 8.4.5, vue-i18n/@intlify 11.5.3, dompurify 3.5.2,
  cross-spawn 7.1.2, parse5 8.1.1, terser 5.51.4). Individual Dependabot
  PRs for these couldn't pass CI on their own, since each fixed one
  advisory while the others kept `npm audit --audit-level=high` failing.

## [0.7.2] - 2026-11-12

### Changed
- Routine Dependabot dependency bumps (ruff, fastapi, openai, pytest,
  vite, vue, vue-i18n, jsdom, dompurify, marked, vitest, eslint,
  eslint-plugin-vue, docker/login-action).
- Bumped `pymupdf` from 1.28.2 to 2.0 (used for PDF text extraction in
  resume import and first-page rasterization of certification PDFs).

### Security
- Bumped the frontend build-time transitive dependencies `fast-uri`
  (3.1.8 → 3.1.9; GHSA-w74x-v6f9-j3xg, GHSA-wjr9-j795-jxcr,
  GHSA-xhq7-xmqj-769h, GHSA-333x-w4r6-6crp) and `serialize-javascript`
  (7.1.2 → 7.1.4; GHSA-m5mm-p8h7-m29v), both pulled in via
  `vite-plugin-pwa` → `workbox-build` as development (build-time)
  dependencies.
- The Docker runtime image now upgrades pip to at least 26.2.2 before
  installing dependencies, replacing the base image's pip 26.2.1 whose
  vendored `certifi` still trusted emSign root CAs with compromised
  intermediate keys (GHSA-6q48-6c7w-9gw2). Only affects `pip install`
  inside the image, not the running app.

## [0.7.1] - 2026-10-22

### Changed
- The Docker runtime image now uses Python 3.14 (was 3.12), along with
  routine Dependabot dependency bumps (vite, eslint, ruff, openai,
  vue-echarts, @vitejs/plugin-vue).

### Security
- Bumped the Docker frontend build stage's `node:26-slim` base image from
  Node.js 26.10.0 to 26.12.1, picking up the October 21, 2026 Node.js
  security release (CVE-2026-111497 Brotli decoder RCE, plus TLS/DNS
  fixes). Node.js is only used to build the frontend and is not present
  in the runtime image, so running containers were not directly exposed;
  rebuild your image to pick up the patched build toolchain. CI now sets
  `check-latest: true` so it always builds on the newest Node.js 22.x.

## [0.7.0] - 2026-10-17

### Added
- Resume generation can now include your Vision and/or per-horizon Career
  Goals, each gated behind its own opt-in "include in resume" toggle
  (default off, so no existing resume content changes unless you turn it
  on) — on the Vision page and the Dashboard's Career Goals card
  respectively.
- A new Markdown-template path for the resume (alongside the existing
  Word-template one): upload a `.md` file with plain `{{ tag }}` Jinja2
  placeholders and generate a filled-in Markdown resume on demand, with
  the same per-section bullet/table format choice the Word templates use.
- Resume generation can now include a new combined "Activities & Links"
  section, drawing from data you'd already recorded but that never
  appeared on the resume before: profile links, portfolio items, and
  activity types (e.g. talks given) you opt in via their own
  "include in resume" toggle — on the Profile, Portfolio, and Activity
  ("Manage types") pages respectively. All default off.
- A new Personal Values field (Vision page), for a short personal
  statement about what you value in how you work — shown on the resume
  by default (toggleable off), since this is a brand-new field with
  nothing to accidentally expose on upgrade.

### Fixed
- Revert the `mcp` dependency to 1.30.0: a Dependabot bump to 2.3.0 broke
  the optional MCP server (`mcp>=2.0` made `Server`'s `description`
  argument keyword-only, which `fastapi-mcp` 0.4.0 doesn't account for)
  and failed `backend-tests` on `main` after merge. Dependabot is now
  configured to stop proposing `mcp>=2.0.0` until `fastapi-mcp` catches up.

## [0.5.2] - 2026-10-10

### Security
- `npm ci` (CI and the Docker build) now runs with `--ignore-scripts`,
  so a compromised npm dependency can't execute arbitrary code at
  install time (the vector behind several recent npm supply-chain
  worms). No package in this project's dependency tree relies on an
  install script to function.
- CI now runs [`pip-audit`](https://github.com/pypa/pip-audit) against
  `requirements.txt` and `npm audit --audit-level=high` against the
  frontend lockfile on every push and pull request, catching known
  CVEs in dependencies before merge instead of waiting for Dependabot's
  weekly scan.

### Fixed
- Reverted the `mcp` dependency to `1.30.0` (a Dependabot PR had bumped
  it to `2.2.0`, breaking the optional MCP server: `fastapi-mcp` 0.4.0
  still calls the mcp SDK's 1.x `Server(name, description)` positional
  signature, which `mcp>=2.0` made keyword-only).

## [0.5.1] - 2026-10-08

### Added
- CI now runs [`gitleaks`](https://github.com/gitleaks/gitleaks) on every
  push and pull request, scanning full git history for committed secrets
  (API keys, tokens, private keys).
- CI now runs [CodeQL](https://codeql.github.com/) static analysis
  (Python and JavaScript/TypeScript) on every push and pull request to
  `main`, plus a weekly scheduled scan, looking for exploitable
  patterns in the app's own code (injection, path traversal, unsafe
  file handling) rather than known CVEs in dependencies. Results show
  up under the repo's Security tab.
- Added a unit test setup for `frontend/` (Vitest + `@vue/test-utils`,
  previously untested): `npm run test` from `frontend/`, wired into
  `make check` and the `frontend-build` CI job. Starting coverage is
  `hue.js`, `theme.js`, and the `GlobalSearch` component.

### Changed
- README now leads with the app icon, CI/release/license badges, and
  the quick-update demo GIF, above the "Why" section, so a reader sees
  what the app looks like before the pitch.

### Security
- All third-party GitHub Actions are now pinned to a full commit SHA
  (with the version as a trailing comment) instead of a mutable tag, so
  a compromised or re-pointed tag can't silently run different code in
  CI. Dependabot's existing `github-actions` ecosystem entry keeps these
  pins up to date. CI jobs that were missing an explicit `permissions:`
  block (`backend-tests`, `frontend-build`) now declare `contents: read`
  instead of relying on the repository's default.
- `requirements.txt`/`requirements-dev.txt` now pin exact versions
  (`==`) instead of a floating lower bound (`>=`), so `pip install`
  can't silently pull in a newer, unreviewed (or compromised) release.
  Dependabot's existing weekly `pip` entry will keep these current.
- The Docker base images (`node:26-slim`, `python:3.12-slim`) are now
  pinned to their multi-arch manifest-list digest in addition to the
  tag, for the same reason. Dependabot's `docker` entry keeps the
  digest current.
- Enabled Dependabot vulnerability alerts and security updates on
  GitHub (previously off), so a disclosed CVE in a dependency now
  triggers an alert/PR immediately instead of waiting for the next
  weekly scheduled check.
- Fixed 4 CodeQL `py/path-injection` code scanning alerts: the SPA
  fallback route (`app/main.py`) and the backup-import portfolio file
  writer (`app/backup_import.py`) now validate the resolved path stays
  inside their intended root directory using a pattern CodeQL
  recognizes as sanitized, instead of `Path.is_relative_to()`/
  `Path.suffix` alone. (A 5th alert, `py/stack-trace-exposure` on the
  LLM connection test endpoint, was dismissed as a deliberate,
  documented feature — see `docs/FEATURES.md`'s "Test connection"
  entry — rather than fixed.)

## [0.5.0] - 2026-10-05

### Added
- Certification upload (Activity page) and Resume Import now accept
  `.pdf` in addition to their existing formats. A certification `.pdf`
  has its first page rasterized to an image and goes through the same
  vision-based extraction as an uploaded image; Resume Import reads a
  `.pdf`'s embedded text (no OCR, so a scanned/image-only PDF is
  rejected the same way an empty `.docx` already was). New dependency:
  `pymupdf` (a pure wheel, no system packages needed).
- Skills page: a skill not seen in 180+ days now gets a "Stale" tag next
  to its last-seen date, the same visual pattern Certifications already
  uses for an expired certification.
- Certifications page: a new "Considering / Planned" tab tracks
  certifications you're considering or scheduled to take, separate from
  the existing "Acquired" tab. A "Mark as acquired" action converts a
  candidate into a regular certification entry (through the same
  evidence/skill-extraction path manual entry uses) and removes it from
  the candidates list.
- Bookmarks: a new page for saving links with a manually-entered title
  and an optional memo — no automatic title fetching, no LLM/evidence
  involvement, just a flat list you manage yourself.
- Optional MCP server: set `SKILLGROWTH_MCP_ENABLED=1` to mount an MCP
  server at `/mcp` (off by default) so an MCP client can read and add your
  career data through conversation. Covers read/add/update across
  activity, certifications (including candidates), bookmarks, skills,
  profile, portfolio, self feedback, self PR, goals, and vision —
  deliberately no delete operations, Settings, backup, LLM-only
  endpoints, or file uploads. Respects the existing Basic Auth gate when
  both are enabled. New dependencies: `fastapi-mcp`, `mcp` (pinned below
  2.0 for compatibility).

### Fixed
- README's "Known limitations" no longer claims "no resume/CV parsing by
  design", which contradicted the Resume Import feature described earlier
  in the same file; replaced with the actual limitation (`.docx` only, no
  PDF or other formats).
- `docs/FEATURES.md`/`FEATURES.ja.md`'s Settings backup description now
  lists rirekisho personal info/templates, which `POST /api/backup/export`
  already includes but the docs had omitted.

## [0.4.0] - 2026-10-03

### Added
- Resume Import: upload an existing resume (`.docx`) and let the LLM draft
  Education/Employment/Project/Certification/Self-PR entries from it. The
  draft is never auto-saved — each item is reviewed, edited, and confirmed
  individually before being created through the same endpoints manual
  entry uses, so existing invariants apply automatically. A skill the LLM
  could match to a specific project in the resume can be registered linked
  to that project (showing up in Skills and the Skill Network); a skill it
  couldn't tie to any project is shown for reference only.
- Education, Employment, and Project entries on the Profile page can now be
  edited in place, not just added and deleted.

### Changed
- Skill Network node labels are a bit larger (11px → 14px) for legibility,
  and its label wrap width, node spacing, and edge length are now
  adjustable (remembered per-browser) instead of fixed.

### Fixed
- Skill extraction's category for a newly created skill now matches the
  language of the text it was extracted from, instead of always defaulting
  to Japanese category labels (e.g. "技術") regardless of what language a
  quick update, evidence entry, or profile description was written in.
- A skill's "last seen" date is now updated when the LLM matches it by
  `skill_id` (reusing an existing skill it was given the id for), not just
  when it's matched by name — previously that case silently left "last
  seen" stale even though a new activity/evidence link for the skill was
  being recorded.

## [0.3.2] - 2026-10-03

### Security
- Backup restore now re-checks the "portfolio items may only link to a
  standalone project" rule before restoring a `PortfolioItem`, dropping the
  association instead of restoring it as-is. Restoring a hand-edited backup,
  or one taken before this rule existed, could otherwise bypass the
  server-side check and recreate a portfolio item pointing at an
  employer-tied project.

### Fixed
- Evidence-based skill extraction no longer creates a case-insensitive
  duplicate skill (e.g. "python" alongside an existing "Python") when the
  LLM match response omits `skill_id`. It now reuses the existing skill via
  the same name-matching path already used by manual skill creation and CSV
  import.
- `PUT /api/goals/{horizon}` now rejects a horizon outside the fixed
  this_year/5_years/10_years set (400) instead of silently creating a
  permanently invisible goal row; backup restore applies the same check.

## [0.3.1] - 2026-09-30

### Added
- The sidebar can now be resized by dragging its right edge (the width
  is remembered across sessions). The default width is also wider than
  before, so labels like "Self Feedback" (セルフフィードバック) aren't
  clipped by the fixed-width ellipsis.

### Changed
- The sidebar's brand title is a bit larger (0.95rem → 1.1rem, with the
  logo mark scaled up to match) for better legibility.

### Fixed
- Settings' page-level description ("Configure the LLM connection...")
  was shown under every tab (Appearance, Data Management, About), not
  just LLM Connection; moved it under that tab's own card instead.
- Personal info photo upload and evidence image upload now reject
  extensions outside an image allowlist (matching the existing Portfolio
  upload check), closing a gap where an uploaded `.svg` could be
  rendered inline by the browser instead of as a plain image. The
  evidence-image Vision LLM call also now maps `.gif`/`.webp` to their
  correct MIME type instead of mislabeling every non-PNG upload as JPEG.
- `GET /api/skills/{id}` for an unknown id now returns 404 instead of a
  raw 500 (a response-model validation error, since every other Skill
  endpoint already 404s on a missing id but this one didn't check).
- "Reset all data" now also deletes personal-info photo, evidence image,
  and rirekisho-template files from disk — it previously only cleared
  Portfolio and resume-template uploads, leaving the rest behind despite
  the DB rows for them being gone.
- Skills, Certifications, Profile (education/employment/project/link),
  Dashboard (goal/quick-update), Activity, Resume/Rirekisho (personal
  info, photo, templates, exports, Self PR), and Portfolio forms now
  show an error message when a save, delete, or download request fails,
  instead of failing silently (the dialog/form just sat there with no
  feedback and only a console error).
- Picking a result from the top-bar search now scrolls to and briefly
  highlights the matching skill/portfolio item/activity entry, instead
  of only opening its list page (which could leave you to hunt for it
  yourself, especially on Activity's paginated feed).

## [0.3.0] - 2026-09-27

### Added
- Rirekisho (履歴書) generation, on the Resume page: a "Personal info" form
  (name, date of birth, address, phone, email, a photo) plus your own
  rirekisho-formatted `.docx` template upload, filled in with that info
  and your existing education/work history, certifications, and Self PR —
  the same deterministic, no-LLM approach as the existing Word template
  export, but for the standardized Japanese personal-history form, which
  is a distinct document from this app's existing resume
  (shokumu-keirekisho) generator. Gender, dependents, commute time, the
  "requests" column, and motivation for applying are deliberately not
  stored, since each varies per application or is sensitive with little
  value in a portable career record — left for the template to leave
  blank for hand-filling.
- A "Connections" page: a force-directed node/edge graph of how skills
  connect to the certifications, education, employment, projects, and
  portfolio pieces that back them. Deliberately excludes day-to-day
  activity entries (reading, talks, quick updates) — the activity log
  grows without bound, and including it would turn the graph into an
  unreadable tangle over time.
- An optional HTTP Basic Auth gate, off by default: set
  `SKILLGROWTH_BASIC_AUTH_USER` and `SKILLGROWTH_BASIC_AUTH_PASS` to
  require that username/password on every request except `/api/health`
  (kept open so the Docker `HEALTHCHECK` doesn't start failing). Leaves
  the app fully unauthenticated when unset, as before — for anyone
  exposing their instance to the internet rather than a local
  network/VPN and wanting a minimal gate without a reverse proxy.
- PWA support (`vite-plugin-pwa`): an installable web app manifest and a
  service worker that precaches static assets only, so a mobile browser
  can "Add to Home Screen" and launch skillgrowth without browser UI. API
  requests stay network-only.
- An optional "Target industry" field when starting a Career Consult
  conversation, asking the consultant to specialize its advice for that
  industry using its own knowledge (no web search or tool use involved).
  Set per-conversation rather than as a global setting, so a
  manufacturing-focused conversation and an AI/IT-focused one can be kept
  side by side — shown as a small tag next to each conversation's title.
- A global search box in the top bar, matching keywords across Skills,
  Activity, and Portfolio (SQLite FTS5), grouped by type with a snippet;
  picking a result navigates to that entity's page.
- A dedicated Certifications page (new sidebar entry), listing every
  certification with its acquisition date and an optional expiry date
  (flagged with a badge once past), and letting you edit or delete an
  entry directly — including backfilling an expiry date onto a
  certification added before this page existed, which the Activity feed
  has no way to do.
- A `GET /api/health` endpoint (200 with a live DB connection, 503
  otherwise) and a Docker `HEALTHCHECK` that polls it, so container
  orchestrators, reverse proxies, and uptime monitors can check liveness
  without hitting an unrelated endpoint.
- A "Customize this consultant" field on the AI Integration page (Career
  Consult), appended to the base system prompt — tone, focus areas,
  anything to always keep in mind. Scoped to Career Consult only: the
  other two AI features parse a strict JSON shape out of the LLM's
  reply, so a user-edited prompt there risks breaking that parsing;
  Career Consult is free-form chat with nothing to break.
- A "Certifications only" filter on the Activity feed, sorting matches by
  their recorded date instead of upload time. Any activity with a
  recorded date now also shows it under its feed entry.
- Backend logging to a rotating file at `data/logs/app.log` (5MB per
  file, 5 backups kept), so unhandled-exception tracebacks survive past
  the container's live console output.
- An optional 1-5 proficiency rating on each skill, set manually from the
  Skills page's add/edit form (a star picker that shows what each level
  means as you rate it). Left unset until rated.
- A "Sample" tag on skills and Activity feed entries that came from
  "Try it with sample data," so they're distinguishable from your own
  data before you reset it.
- A "Reset all data" action on the Settings page, wiping everything
  (your own data, sample data, and the LLM connection settings) back to
  a fresh install. Irreversible, so it requires a warning dialog and
  then typing `RESET` to confirm.

- An "include in resume" switch on each certification (Activity feed),
  mirroring Skills' switch of the same name — resume_builder.py's
  Certifications section now respects it.

### Fixed
- A Career Consult session's "Target industry" was exported in a data
  backup but silently dropped on restore — the field existed on the
  model but the backup importer's `ConsultSession` construction never
  read it back out.
- Adding a certification from the Activity page tagged its feed entry as
  generic "Learning" rather than "Certification" — only the separate
  certificate-image upload path got the right tag. Every other activity
  type (reading, talk given/attended, other, custom types) already
  showed the correct generic tag and is unaffected.
- The sidebar was narrow enough that a longer nav label ("Self Feedback")
  triggered a horizontal scrollbar inside it; widened the sidebar and
  fixed the underlying overflow-x gap so this can't recur for any label.
- The certification row in Activity's "Manage types" dialog had its label
  competing for space with its full-sentence hint the same way a label
  competes with two short buttons on every other row, squeezing the hint
  into a cramped column instead of letting it wrap normally.

### Changed
- The sidebar's 13 flat nav items are now grouped into 5 collapsible
  categories (Overview, Direction, Activity & Skills, Background,
  Output), plus a standalone Settings entry — it had grown hard to scan.
  "Connections" is renamed "Skill Network" and "AI Integration" is
  renamed "AI Career Support," both purely cosmetic (no route/behavior
  change).
- The Settings page is split into four tabs (Appearance, LLM Connection,
  Data Management, About) instead of a long flat stack of cards, for the
  same reason.
- The Concept page's loop and design-principle text is corrected to
  match the app as it exists now: the "LLM features aren't thoroughly
  vetted yet" caveat no longer reads as if it covers resume/rirekisho
  generation (both are LLM-free); step 5 and the loop note now mention
  rirekisho generation and Certifications; the note clarifies Portfolio
  and Skill Network sit outside the append-only activity log rather than
  being another view onto it; the self-hosted principle now mentions the
  optional Basic Auth gate; the activity-over-self-assessment principle
  now notes skill proficiency as its one deliberate exception.
- The Dashboard's skill growth timeline (a step-line chart of cumulative
  skill count) is replaced with a bar chart of skill-improving actions
  per month — reviewer feedback found the cumulative count less useful
  than seeing ongoing skill-building activity. `GET /api/skills/timeline`
  is replaced by `GET /api/skills/action-counts`.
- A fresh install's LLM text/vision model fields now start empty instead
  of pre-filled with `gpt-4o-mini` — a hardcoded default reads as stale
  the moment a provider retires or renames it, and it wasn't going to age
  any better than that one did. The Settings page still shows it as a
  placeholder/example; leaving it unset surfaces the provider's own
  "model is required" error clearly rather than silently trying a name
  that may no longer exist.

## [0.2.6] - 2026-09-26

### Added
- **Self Feedback**, a new page for structured periodic self-review: pick
  any date and write three things side by side — what you did, your
  reflection on it, and what to carry forward. Past entries are listed
  the same way, fully editable and deletable (`GET/POST /api/self-feedback`,
  `PUT/DELETE /api/self-feedback/{id}`), included in backup/restore.
- A demo GIF at the top of the README's Screenshots section, showing the
  Quick update → skill extraction → Skills page loop end to end.

### Removed
- The Dashboard's "Reflect" card (mark a timestamp, optional comment,
  browse history) — superseded by Self Feedback. The underlying
  `ReflectionLog` table and any existing reflections are **not**
  deleted (still included in backup/restore), just no longer written to
  or shown anywhere.

### Fixed
- The Self Feedback "Edit entry" dialog and the Activity page's "Manage
  types" dialog were both a fixed pixel width wider than a phone screen,
  cutting off their Save/Close buttons off-screen with no way to reach
  them. Both now cap at 92% of the viewport width.
- The Dashboard's "Career path goals" three columns (this year / 5 years /
  10 years) stayed side by side at any screen width, squeezing each
  column's Edit/History buttons into overlapping, unreadable text on a
  phone. Now stacks to one column below 768px; unchanged above it.

### Security
- Portfolio file uploads now only accept the file types the page is
  actually for (PDFs, spreadsheets, photos) instead of any file type.

### Changed
- The sidebar now defaults to collapsed on a first visit from a
  phone-width screen (≤768px) instead of always starting expanded — it
  was eating roughly half the viewport there. Once toggled either way,
  that explicit choice is remembered regardless of screen width, same as
  before.
- Added indexes on every foreign-key column (`SkillLink.evidence_id`/
  `skill_id`, `Education`/`Employment`/`Project`/`LearningActivity`'s
  `evidence_id`, `Project.employment_id`, `PortfolioItem.project_id`,
  `PortfolioLink`/`PortfolioFile.portfolio_item_id`,
  `ConsultMessage.session_id`) — a no-op on a fresh install, applied to
  existing installs' databases on next startup. Doesn't change behavior
  at today's data volumes; keeps lookups cheap as they grow.
- The list of existing skills sent to the LLM on every skill-extraction
  and Career Consult/gap-check/growth-guidance call is now capped at the
  300 most recently observed, instead of unbounded — keeps prompt
  size/latency from growing indefinitely over years of use.
- `docs/CONTRIBUTING.md` now sets expectations about response time
  (solo-maintained, no guaranteed turnaround).

## [0.2.5] - 2026-09-26

### Added
- `CODE_OF_CONDUCT.md` (Contributor Covenant), GitHub issue templates for
  bug reports and feature requests, a pull request template, and a
  contribution workflow (reporting bugs, opening PRs) documented in
  `docs/CONTRIBUTING.md`.
- A CI status badge in `README.md`.
- A `docker-publish` workflow that builds and pushes multi-arch
  (`linux/amd64`, `linux/arm64`) images to `ghcr.io/tkm112345/skillgrowth`
  on each tagged release, plus a `docker run` quick-start option in
  `README.md` for running that image without cloning the repo.
- `SECURITY.md`, documenting how to report a vulnerability and this
  project's scope (single-user self-hosted; no auth/multi-tenancy reports).
- A "Jump to month" dropdown on the Activity page, grouped by year with a
  count per month, backed by a new `GET /api/evidence/months` aggregate
  endpoint. Picking a month replaces the feed with just that month's
  entries (`GET /api/evidence` now also accepts `year`/`month` filters) —
  this scales to a long-running log without having to page through
  everything in between to reach an old month.
- Activity types are now user-managed instead of a fixed list. A "Manage
  types" dialog on the Activity page lets you add, rename, and delete
  types (`GET/POST /api/learning/types`, `PUT/DELETE
  /api/learning/types/{id}`); the app still seeds the same 5 defaults on
  first run. "Certification" stays a built-in, protected type, since it
  drives the resume's Certifications section and the certificate-image
  upload field — it can't be renamed or deleted. Deleting a custom type
  only removes it from the picker; activities already recorded with it
  keep it as plain text. Included in backup/restore.

### Security
- `GET /api/settings` no longer returns the LLM API key in plaintext; it's
  masked in responses, and saving/testing settings without changing it now
  reuses the stored key server-side instead of requiring it to be retyped.
- Certification image evidence uploads (`POST /api/evidence/image`) now
  enforce the same 10MB size limit as portfolio file uploads, closing a
  disk-exhaustion gap where that endpoint had no limit at all.
- The Docker image now runs the app as a non-root user instead of root.
  A `docker-entrypoint.sh` chowns `/app/data` to that user on every
  container start before dropping privileges (via `gosu`), so installs
  upgrading from the old always-root image keep working even though their
  existing data directory was created by root.

### Fixed
- The Resume page's "Word template" section (upload a .docx template, fill
  it with current data) was silently missing from every render. A literal
  `{{p self_pr }}` example in the hint text broke vue-i18n's message
  compiler, which threw before the section could mount; the example is now
  escaped so it renders as intended.
- The Profile page's "Other projects" section had no empty-state message
  when it had no entries, unlike Education, Work history, and Links right
  next to it.
- The sidebar collapse/expand button had no accessible name (icon-only,
  no `aria-label`), so screen reader users couldn't tell what it did.
- Vision and Career path goals showed a "Last updated" timestamp even when
  nothing had ever been saved (the API synthesized a fresh timestamp for an
  unsaved default row). Both now return `null` until an actual save happens.
- The Concept page's "core loop" diagram: step 1's label text overlapped the
  card header on narrower renders.
- The Skills page showed two redundant empty-state messages ("No Data" from
  the table plus a separate illustration) when no skills were recorded yet.

### Changed
- The Dashboard's "New here?" link is now a more visible pill-style button
  instead of small inline text.
- Added a short clarifying hint to the "Quick update" and "Career path
  goals" cards on the Dashboard, since their overlap with the Activity page
  and the Vision page respectively wasn't obvious at a glance.
- Bumped the base font size (13px → 16px, and Element Plus's small variant
  12px → 14px) — the previous size read as slightly small.
- The Portfolio "Add deliverable" dialog and the Activity page's "Add an
  activity" form used a fixed label-width narrow enough that the larger
  font size above made longer labels ("Linked project (optional)",
  "Certificate image (optional)") wrap awkwardly mid-word. Both forms now
  put labels above their fields instead of beside them.
- Clarified the "Linked project" hint on the Portfolio "Add deliverable"
  dialog to say where to create a linkable project (Profile → "Other
  projects") — it previously only described the filter rule (no employer
  tie), not where such a project comes from.

## [0.2.4] - 2026-09-24

### Added
- Backend linting/formatting with [ruff](https://docs.astral.sh/ruff/) and
  frontend linting with ESLint, unified behind `make check` (and `make
  lint` for a faster subset) and enforced in CI. See
  `docs/CONTRIBUTING.md`.
- A Claude Code `PreToolUse` hook (`.claude/hooks/protect_db.py`) that
  blocks Bash commands which would delete/overwrite
  `data/skillgrowth.db` while the app container is running, plus two
  Claude Code skills (`release-cutting`, `schema-migration`) that carry
  the step-by-step procedures previously spelled out in full in
  `CLAUDE.md`.

### Security
- CI now runs [`invisible-unicode-check`](https://github.com/tkm112345/invisible-unicode-check)
  on every pull request, blocking merges that introduce invisible or
  adversarial Unicode (GlassWorm-style payload encoding, Trojan Source).
- Dependabot is configured for pip, npm, Docker base images, and GitHub
  Actions, with a 7-day cooldown before a newly published version is
  proposed, to avoid pulling in a version before a supply-chain
  compromise in it would typically be caught.

## [0.2.3] - 2026-09-24

### Added
- A new Portfolio page for tracking deliverables and work samples: each
  item has a title, a free-text description (deliberately not run through
  skill extraction), any number of links, and any number of uploaded files
  (PDF, spreadsheets, photos, etc. — no extension restriction, 10MB per
  file). An item can optionally link to an existing Project, but only a
  standalone one not tied to an employer — enforced server-side, not just
  hidden in the UI — so a portfolio item can never identify who you work
  for. Included in data backup/restore, with uploaded file content
  embedded like Word resume templates.
- Word template resume export: upload a `.docx` file with tags like
  `{{p self_pr }}` (see the in-app tag reference on the Resume page) and
  generate a filled copy on demand — deterministic, no LLM involved, same
  as the existing Markdown resume generator which it runs alongside.
  Multiple templates can be saved and switched between. Work history,
  projects, skills, and certifications can each be rendered as a bullet
  list or a native Word table, chosen per template from the UI. Included
  in data backup/restore (with the template file itself embedded, unlike
  certificate images).
- A "Reflect" card on the Dashboard: shows what's changed (new skills,
  new activity, whether Vision or any career goal was edited) since you
  last marked yourself as having reflected, or everything so far if you
  never have. An "I reflected" button logs a new timestamp and resets
  the count — a deliberately explicit action, not inferred from editing
  anything. Included in data backup/restore. Fills the "Reflect" step of
  the Concept page's core loop, which previously had no feature behind
  it.
- Reflect entries can now carry an optional comment, and a "History"
  link browses past reflections (date + comment), 5 at a time.
- A global "skill extraction" toggle in Settings, **off by default**:
  when off, Quick update, Activity, and Profile's free-text fields save
  instantly with no LLM call; turn it on for automatic skill extraction
  from that text, at the cost of waiting on the LLM for every save.
  Certification image extraction is unaffected either way.

## [0.2.2] - 2026-09-23

### Added
- Screenshots in README.md (Dashboard, Skills, Activity, Resume), captured
  against the built-in sample data.
- A terminology note in README.md and both FEATURES docs clarifying that
  "skill" throughout this app means the user's own career/professional
  skill, not an AI/agent "skill" such as a Claude Code Skill.
- The Activity feed now groups entries under a year/month heading (e.g.
  "September 2026") instead of one flat chronological list.

### Removed
- `.env.example` and all env-var-based LLM configuration plumbing
  (`load_dotenv()` in `app/main.py`, `env_file` in `docker-compose.yml`,
  the `python-dotenv` dependency). Nothing in the app read those variables
  any more — LLM connection settings have lived in the database, edited
  from the Settings page, since that feature was added; the `.env`-based
  docs and wiring were stale leftovers from before that.

## [0.2.1] - 2026-09-22

### Added
- A "Why" section on both the Concept page and README.md explaining the
  problem skillgrowth actually solves: career history usually ends up on
  someone else's platform (a recruiter's site, an employer's internal
  system) and was never really yours to keep — skillgrowth exists so you
  can own and keep building that record yourself, on your own server, on
  your own initiative.
- README.md documents confirmed-working example LLM configurations
  (OpenAI, Ollama, Claude, Gemini) with base URLs and provider-specific
  caveats, plus a note that neither Anthropic nor OpenAI allow
  third-party apps to authenticate via a consumer subscription login —
  an API key is the only option for any provider.
- Career Consult: a saved, multi-turn chat with an AI career consultant
  on the AI Integration page. Every message sends the full conversation
  history plus a context block built from your skills, activity,
  education, work history, Self PR, Vision, and career path goals, so
  advice is grounded in real data rather than generic. Conversations
  persist (list, resume, delete) and are included in data backup/restore.
  If the AI's reply fails, the message you sent is never lost — it's
  committed before the LLM is even called.
- Resume snapshots can be edited directly as Markdown after generation, in
  place, with an `edited_at` timestamp shown alongside the original
  generation date.
- Self PR entries can be edited in place, and any past entry can be
  explicitly selected as the one used in the generated resume — not just
  whichever is newest.
- Skills can be edited (name/category) directly from the Skills page, and
  each skill has an "include in resume" switch controlling whether it
  appears in a generated resume, independent of everywhere else it's
  still tracked.
- A lightweight schema-migration helper (`app/db.py::_ensure_column`) so
  a column added to an existing model doesn't crash already-deployed
  instances the next time it's written to.
- GitHub repository topics (`self-hosted`, `career`, `career-development`,
  `skill-tracking`, `resume-builder`, `fastapi`, `vuejs`, `sqlite`).
- Project-level `CLAUDE.md` and this changelog.

### Changed
- The Concept page's core loop and design principles were rewritten to
  reflect that the app is LLM-optional, not LLM-premised: a new fifth
  principle ("LLM-optional, not LLM-required") was added, and the loop
  diagram now notes it's skipped entirely for a direct skill add or CSV
  import, with career path goals / Vision / Self PR / resume generation
  sitting outside the loop altogether.
- The Concept page's core loop content itself was reworked into five
  steps (Vision → Track skills/activity → Record education/work/projects
  → Reflect against your Vision → Prepare for your next career move), and
  its shape changed from a single closed circle to a 4-step main loop
  (step 4 flows back to step 1) with step 5 drawn as a separate,
  occasional branch off of step 4 rather than a step every pass takes.
- The tagline was reframed from "grows alongside your career" to "grows
  together with you," to make the tool's relationship to the person using
  it, not just their career data, explicit.
- The sidebar's GitHub issue/PR encouragement moved out of Settings'
  "About this app" dialog into a dedicated, prominent "Contribute" button
  above the sidebar's copyright line, visible from every page.

### Fixed
- Two accuracy issues found in a self-review of the Concept page rework
  above: growth guidance was missing from step 5's description even
  though it's one of only two AI Integration features (job-posting gap
  check was the only one mentioned); and the loop's note about the
  append-only activity log incorrectly listed Vision as one of the
  screens backed by it — Vision is deliberately outside that log
  entirely, same as career path goals, Self PR, and resume generation.
  Also clarified that step 5's "LLM-backed features haven't been
  thoroughly vetted yet" is a reliability caveat about the gap check and
  growth guidance specifically (not enough real-world use yet to vouch
  for suggestion quality) — not a claim that they don't exist. Both are
  already built and working, same as resume generation (which was never
  LLM-backed to begin with).
- Resume generation would crash (`no such column`) on any instance that
  had already generated a resume before this change, because
  `ExportSnapshot.edited_at` was added to an existing table with no way
  to backfill it on upgrade. Fixed by the migration helper above.

## [0.2.0] - 2026-09-22

### Added
- Vision page: one free-form, unstructured box for a rough sketch of the
  career you're aiming for, separate from the Dashboard's three
  time-boxed career path goals.
- Career path goals gained an explicit edit mode (Cancel reverts a draft,
  Save commits it) and full, paginated edit history.
- Self PR field on the Resume page, with paginated history.
- AI Integration page: growth guidance and job-posting gap check, split
  out from Dashboard/Resume so it's the only page that calls an LLM on
  demand.
- Settings: Appearance (language, light/dark/system theme, an accent
  color from the app's 8-hue palette), a dedicated LLM connection card,
  and an About panel (version, license).

### Changed
- Resume generation is fully LLM-free: your data is filled into a fixed
  Markdown template, so it works even without an LLM configured.
- The Activity page absorbs what used to be a separate Learning Log page
  — add a reading/talk/certification entry and browse the full activity
  feed in one place.
- Renamed "Evidence Log / 証拠ログ" to "Activity / アクティビティ"
  throughout the UI and docs.

### Fixed
- The sidebar app icon silently failed to load — a static-file-serving
  bug in the SPA fallback route was returning `index.html` for
  `/favicon.svg` instead of the actual file.
- Theme color changes had no visible effect in dark mode — a CSS
  specificity conflict against Element Plus's own dark stylesheet.

## [0.1.0] - 2026-09-22

Initial tagged release: a self-hosted career tracker that grows alongside
your career.

### Added
- Append-only evidence log with LLM-based skill extraction and matching.
- Dashboard: career path goals, skill growth timeline, category
  breakdown, quick updates, goal-based growth guidance.
- Profile: education, employment (with nested projects), standalone
  projects, external links.
- Learning log with certificate image OCR.
- Skills: manual add, CSV import.
- Resume generation and job-posting gap check.
- Settings: pluggable LLM connection with a test button, JSON data
  backup and restore, one-click sample data.
- English/Japanese UI.

[Unreleased]: https://github.com/tkm112345/skillgrowth/compare/v0.8.2...HEAD
[0.8.2]: https://github.com/tkm112345/skillgrowth/compare/v0.8.1...v0.8.2
[0.8.1]: https://github.com/tkm112345/skillgrowth/compare/v0.8.0...v0.8.1
[0.8.0]: https://github.com/tkm112345/skillgrowth/compare/v0.7.2...v0.8.0
[0.7.2]: https://github.com/tkm112345/skillgrowth/compare/v0.7.1...v0.7.2
[0.7.1]: https://github.com/tkm112345/skillgrowth/compare/v0.7.0...v0.7.1
[0.7.0]: https://github.com/tkm112345/skillgrowth/compare/v0.5.2...v0.7.0
[0.5.2]: https://github.com/tkm112345/skillgrowth/compare/v0.5.1...v0.5.2
[0.5.1]: https://github.com/tkm112345/skillgrowth/compare/v0.5.0...v0.5.1
[0.5.0]: https://github.com/tkm112345/skillgrowth/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/tkm112345/skillgrowth/compare/v0.3.2...v0.4.0
[0.3.2]: https://github.com/tkm112345/skillgrowth/compare/v0.3.1...v0.3.2
[0.3.1]: https://github.com/tkm112345/skillgrowth/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/tkm112345/skillgrowth/compare/v0.2.6...v0.3.0
[0.2.6]: https://github.com/tkm112345/skillgrowth/compare/v0.2.5...v0.2.6
[0.2.5]: https://github.com/tkm112345/skillgrowth/compare/v0.2.4...v0.2.5
[0.2.4]: https://github.com/tkm112345/skillgrowth/compare/v0.2.3...v0.2.4
[0.2.3]: https://github.com/tkm112345/skillgrowth/compare/v0.2.2...v0.2.3
[0.2.2]: https://github.com/tkm112345/skillgrowth/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/tkm112345/skillgrowth/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/tkm112345/skillgrowth/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/tkm112345/skillgrowth/releases/tag/v0.1.0
