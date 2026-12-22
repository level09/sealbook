# Changelog

## Unreleased

- stk 17.4.1: notifications from the runner reach open tabs in the web process.
- stk 17.4.2: core models refer to each other by class, so an app model sharing a core name cannot break startup. Notification and McpToken must be named by class in any relationship.
- stk 17.5.0: `sealbook/seed.py` gives `stk smoke` and `stk db seed` both demo cases, so smoke renders every page with real rows. Fixed what that showed: "1 statements" in the runs feed, hashes read as words in a statement chip, news passages titled by file key on Sources.
- stk 17.9.6: Sealbook no longer copies stk's `config.js`, `components/index.js`, `layout.css` or sign-in layouts, so it gets stk's fixes, the theme set before mount among them. Its colours and shared helpers live in `static/js/sealbook.js` (`configureApp`), loaded from `templates/_head.html`; the sign-in pages extend stk's by name. `layout.html` stays Sealbook's own shell. Smoke now checks every signed-in page in the dark theme too.
- stk 17.10.0: `layout.html` extends stk's layout and fills its blocks (`body_start`, `app_bar`, `sidebar`, `main`, `app_end`, `navigation`, `layout_script`) instead of copying it. `shell.css` loads from `_head.html`, so the sign-in pages get Sealbook's type and colours. Entity pages name their heading block `heading`, since `title` is now the browser tab's.
- stk 17.28.0: new passwords need 15 characters. The agent consent page sends its own content policy, because stk's new `form-action 'self'` stopped Approve and Deny from returning to the agent. `orjson` is Sealbook's own dependency now that stk dropped it. `webauthn` stays below 3.1, whose first choice for a new passkey (ES384) the ledger's verifier does not read. Compose sets `REDIS_URL` and takes the app's health check from the `Dockerfile`, which asks `/health` and allows 60 seconds for migrations.
- pypdf 7.4.2 fixes CVE-2026-150312, where a crafted PDF used a lot of memory. Arabic page text loses the space after some colons and slashes. Pages already read keep their saved text, so their citations do not move.
- Import from Bayanat: drop a bulletin export (JSON, or the zip with its media) on
  Add evidence, see what it holds, import it, and accept what Bayanat's analysts
  decided (analyst titles, labels, verified labels) with one passkey gesture.
- The analyst's method, first pass by agents: triage, a title in English and
  Arabic, fact-only description lines and Bayanat's alleged labels on text, photos
  and video, each resting on the words, box or second it came from; peer review
  with +label, -label and *note; roles and violation categories on incidents.
- To do: one list of what waits on the analyst, opening on Assigned to you; the
  Desk points there instead of repeating it; a shared presence and a candidate
  incident over one set are one row.
- Work stages in Bayanat's words on every item (Machine created, Assigned,
  Updated, Peer review, Returned, Finalized), with assign, mark updated and return
  on the evidence page and a Stage column on Sources.
- The Guide opens with a Bayanat to Sealbook table and covers To do, the work
  stages, the first pass and same-event groups.
- The intake brief is written by its rules when no agent model is set up, and
  next steps fall back to the rule order when a model skips them.
- A case is one page with a tab per case page; same-event groups become incidents
  in one decision.
- Models: Gemini 4 Argon for OCR, Gemini 3.8 Flash for the first pass
  (`ASSESS_MODEL`), Claude Haiku 5.5 as the zero-retention default.
- Models since 2026-11-22: GPT-6.2 Sol for OCR, GPT-6 Luna for the first pass and
  OpenAI text-embedding-3-large for search, because the Google models have no
  zero-retention endpoint without Safety Retention. Search reads text only by
  default (`EMBEDDING_MEDIA`); a server indexed with Gemini rebuilds with
  `stk enrich --rebuild`.
- OCR reads with Claude Opus 5.5 since 2026-12-22: GPT-6.2 Sol lost its
  zero-retention endpoint without Safety Retention, so an account set to ZDR only
  was refused and scans went unread.
- stk 17.3.1: evidence runs are `uv run stk runner`; httpx2 and stk's netguard.
- Docker Compose runs the runner, keeps evidence in a volume and serves TLS through
  Caddy.
- Text gets claims on the zero-retention route: the extraction policy row had
  been left on the private route, so hosted deployments read none
  (`sealbook_0004`).
- The runner reads new uploads before search indexing, and a batch's brief and
  links no longer wait for its indexing.
- Cases show their names; the demo cases have short ones. Add evidence from a
  case opens on that case, and an evidence page keeps its case in the rail.
- Photos and videos are found by what their first pass saw: its words are
  indexed as the item's description, labelled as unconfirmed, and compared with
  what texts say (never with another description).
- Live work: To do, Sources, the rail counts and the evidence page follow
  colleagues' assignments, returns, decisions and review requests without a
  reload, across server processes; the evidence page says who else has it open.
- A case taken from a link or an evidence page stays selected on the incident
  and person pages opened next. Sources' default columns fit a 1280 px screen.
- To do counts decisions; single claims are counted apart.
- Two concurrent bulk assignments of one item answer 400, not 500.
- Plain words where offsets and internal names showed (a photo's copy says "the
  same picture by its fingerprint"): "quoted text" instead of
  character positions, "Content credentials" for C2PA, resemblances instead of the
  noticer.

## v0.2.0-alpha, 2026-10-29

First tagged alpha. Not production ready; measurements are on synthetic data and
small samples (docs/agent-eval.md).

- Licensed under AGPL-3.0-or-later.
- Reported events: extraction quotes what a text reports happened, where and when
  (`reports`), and the linker proposes `same_event` links between sources, for an
  analyst to decide.
- Linker: known and declined candidates no longer fill a run, and a name-only
  mention can reach the person it names.
- Extraction drops mentions that are links, hashtags or sentences; OCR and
  extraction can run on the `anthropic` route (`MODEL_ANTHROPIC`) where a policy row
  allows it.
- `acceptance/eval_extract.py` counts invented people and events per model.
- Fixes: Review detail crash on texts naming places, gazetteer import of a whole
  country.

## Sealbook on stk 17, 2026-10-25

- Depend on the `stkit` package (`>=17.0.2,<18`) instead of a fork of stk. Sealbook's
  modules live in `sealbook/`, each an extension with `init_app(app)`; the app is
  `sealbook.app:app`. `run.py`, `alembic/`, `alembic.ini` and the stk core copies are
  gone.
- One migration, `sealbook_0001`, replaces the 28 fork revisions and depends on
  stk's `stk_0001`. Rebuild local databases: an stk 16 era database is not upgraded.
- The rail is built from each extension's `app.navigation` entries;
  `static/js/navigation.js` is removed.

## Sealbook working tree, 2026-10-23

Unreleased application work. Requires the discovery/segments migrations and local model
configuration for vector search. See [current status](docs/status.md) for tested
behavior and remaining limits.

- Connect picture/audio fingerprint proposals, source-text and actor embeddings,
  colleague corrections, private discussion and targeted live notifications.
- Apply signed same-recording decisions and corrections to source support, with
  reversible projections and actor index refresh.
- Organize architecture, operations, decisions, research, lessons and current state
  under [docs/](docs/README.md). Keep the design document with its dated requirements.
- Add located Arabic text/PDF search, current-model coverage, bounded indexing,
  acquisition cursors and model-reference drift checks.
- Use one 768-dimensional local EmbeddingGemma 2 space for text passages, actor
  profiles and media, with source-linked prepared inputs and signed
  recipe/reference provenance. Live model evaluation is still pending.
- Add a synthetic Arabic/English retrieval set and runner in `acceptance/retrieval/`.

## Inherited stk framework history

The versioned entries below describe the framework's history. They do not describe
the current Sealbook schema, evidence capabilities, or a released deployment.

## v16.1.0 (2026-10-19)

No migration required. Existing databases keep their constraint names and show no drift.

- `APP_NAME`, `APP_TAGLINE` and `APP_DESCRIPTION` settings brand titles and auth pages. The logo lives in one partial, `stk/templates/_brand.html`. The placeholder Terms of Service and Privacy Policy line is removed from login and registration.
- `stk.security.csrf_exempt` lets a signed third-party webhook skip the CSRF token check. Host, API body and pagination checks still apply, and the view must authenticate the caller itself.
- `stk smoke` also visits every parameterless GET page, skipping auth flows, APIs and webhooks, and fails on uncaught page errors.
- Unhandled database errors return 500 and are logged instead of using the SQLAlchemy error code as the status.
- `stk db downgrade -1` accepts relative targets.
- `stk install` and `stk create` reject email addresses the login form would refuse.
- New constraints are named by a convention on `Base.metadata`, so SQLite batch migrations can add foreign keys.
- The navigation drawer starts closed on phones.
- `stk --version` reports the framework version when an app renames its package, and `setup.sh` runs without a terminal.

## v16.0.0 (2026-10-06)

Requires quart-security 2.0.1. Run `uv run stk db upgrade` and `uv run stk protect-mfa` before upgrading an existing deployment. Preserve the MFA encryption keys.

- Require CSRF tokens for application mutations and send them from Axios.
- Use single-use OAuth state, PKCE, signed Google ID tokens, and verified GitHub email. Disable automatic email linking and enforce local MFA and account lockout.
- Rotate Redis session IDs on authentication changes and keep tracking records aligned with revoked sessions.
- Use atomic SQL authentication limits across workers. Apply migration `20261006_0002` before starting the app.
- Bound WebSocket connections, queues, messages, and lifetime. Require same-origin connections and explicit broadcast recipients. Remove automatic audit broadcasts.
- Enforce admin password policy and bound API pagination. Use Argon2id for new passwords; existing hashes still verify.
- Encrypt enrolled and pending MFA seeds. `stk protect-mfa` encrypts dormant accounts and supports key rotation.
- Disable public password registration by default. Set `SECURITY_REGISTERABLE=True` only when required.
- Require unique database and Redis secrets plus TLS certificates in Docker Compose. Keep data services and the app port private.
- Update vulnerable runtime packages and add PostgreSQL and Redis security checks to CI.

See `SECURITY.md` for deployment requirements and review limits.

## v15.0.0 (2026-10-06)

Requires quart-security 2.0.0 and a database migration before startup.
Run `uv run stk db upgrade` to add the shared authentication-state table.
Existing login cookies are invalidated.

- Share database sessions between authentication and application routes.
- Revoke authentication state on logout, password resets, and single-session login.
- Preserve local HTTP cookie configuration and default to secure cookies.
- Pass application settings to password hashing in account commands.
- Add regression checks for startup, copied cookies, session revocation, and TOTP replay.

## v14.1.0 (2026-07-25)

### Added
- `stk doctor`: env, secrets, database, migration state, admin user, vendored
  assets, agent-login exposure, browser, and REPL, each problem with the command
  that fixes it. `--json` for tooling.
- `stk verify --watch`: re-runs only the checks a changed file can break (models
  touch migration drift, templates do not) and prints the remedy under a failure.
- Every verify check now carries its remedy, in the text output and in the JSON.
- `stk new <name>` generates and applies the migration, then prints the URL of the
  page it created. `--no-migrate` opts out.
- Docs: `build-loop.mdx` and `shell.mdx`, both example-first.

### Changed
- Alembic failures report one line plus a next step instead of a traceback.
- CI actions bumped off Node 20 (checkout v7, setup-uv v9, upload-artifact v7).
- `alembic.ini` sets `path_separator`, silencing the deprecation warning.

### Removed
- `stk migrate` and `stk migration-status`, pure aliases for `stk db upgrade` and
  `stk db current`.

## v14.0.0 (2026-07-25)

Bundles the unreleased 13.4.x work (hardened auth via quart-security 1.4.1) with a
new CLI, a frontend upgrade, and three gates that catch failures the old gate could
not see.

### Added
- `stk` command as the single entry point: grouped `--help`, app factory baked in
  (no `QUART_APP`), `python -m stk` and `uv run stk` both work. `quart <command>`
  keeps working.
- `stk shell`: async REPL with the app, a live `db` session, every model, query
  helpers, and top-level `await`. Uses ptpython (dev extra) for highlighting,
  fuzzy completion, and fish-style suggestions; falls back to the stdlib console.
  `stk shell -c "await count(User)"` for one-shot queries and scripts.
- `stk db check`: fails when models have drifted from migrations, measured by
  running migrations onto a throwaway database. Part of `stk verify`, so CI enforces it.
- `stk smoke` now visits `/`, measures WCAG contrast on every button, chip, and
  alert, and fails on text that is invisible against its background.
- `checks.py` asserts every route the report calls guarded actually rejects
  anonymous access.
- `vendor.sh` refreshes pinned frontend assets; versions recorded in
  `stk/static/VERSIONS.txt`.

### Changed
- **Vuetify 3.7.8 to 4.1.6.** Material Design 2 type classes are gone; 67 usages
  renamed to the MD3 names (`text-h5` to `text-headline-small`, and so on). Forks
  with custom templates must do the same rename. Mapping table in
  `.stk/context/frontend.md`.
- Vue 3.3.4 to 3.5.40, now the production build (was shipping the dev build).
  Axios to 1.18.1. Tabler Icons 3.45.0 self-hosted instead of an unpinned CDN.
- `stk/commands.py` (918 lines) split into `stk/cli/`: `agent`, `database`,
  `users`, `reports`, `smoke`, `base`.
- Route auth in `stk inspect routes` is read from the actual guard chain instead
  of guessed from path prefixes.
- `stk verify` prints the tail of a failing check instead of a bare cross.

### Fixed
- Seven security routes (`/change`, `/tf-setup`, `/wan-register`, and others) were
  reported as public while actually requiring auth.
- `GET /mf-recovery` returned 500 to anonymous users: the template used
  `mf_recovery_form` while quart-security passes `recovery_form`.
- Nav filtering mutated state inside a computed, which hung the dashboard under
  Vue 3.5's production reactivity (the dev build only warned).
- Buttons rendered as anchors took the link colour, so a primary button on a
  primary background was invisible. Vuetify 4 ships in CSS cascade layers, which
  let unlayered app CSS win.
- Smoke output redacted the agent-login token by list position, leaking it when a
  page was added.

### Removed
- 5.1MB of unused Material Design Icons (referenced nowhere).
- `register_shellcontext`, replaced by `stk shell`.
- Empty `stk/core/` and `stk/qarina/` packages left over from a killed branch.

## v11.3.0 (2025-12-02)

### Added
- Lite mode: Zero-config startup with `uv sync && flask run` — no Redis required
- Full mode: Optional Redis + Celery via `uv sync --extra full`
- SQLAlchemy-based sessions as default (Redis sessions optional)
- AI-assisted development with AGENTS.md for Claude Code and Cursor

### Changed
- Redis and Celery moved to optional dependencies
- SQLite database path now uses absolute path in `instance/stk.db`
- Updated documentation for lite/full mode workflow
- Simplified README with clearer positioning

## v11.2.0 (2025-04-24)

### Added
- Production-ready Docker configuration with multi-stage builds
- PostgreSQL service in Docker Compose setup
- Improved environment variable handling for Docker
- Support for user-specific Docker UID configuration
- Enhanced setup.sh script with Docker configuration option

### Changed
- Optimized Dockerfile with multi-stage build for smaller, more secure images
- Fixed Redis connectivity by using correct environment variables
- Improved nginx configuration with proper retry settings
- Enhanced tmpfs configuration for better performance
- Added proper health checks for all Docker services

## v11.1.0 (2025-03-30)

### Added
- Migrated from pip/venv to uv for package management
- Faster installation and dependency resolution
- Better Python environment isolation

### Changed
- Updated setup.sh script to use uv instead of venv
- Modified Dockerfile to use uv for package installation
- Updated documentation to reference uv

## v11.0 (2023-03-27)

### Added
- New activity model to track user actions like creating and editing users/roles
- Cursor Rules for improved code generation and assistance
- Comprehensive documentation for Cursor Rules approach

### Changed
- Improved user and roles tables design in both frontend and backend
- Transitioned from OpenAI integration to Cursor Rules for code generation
- Enhanced admin user creation with better console output

### Removed
- Removed flask-openai dependency and related code generation commands
- Removed OpenAI API key requirements

### Fixed
- Various UI and UX improvements
- Code cleanup and bug fixes 