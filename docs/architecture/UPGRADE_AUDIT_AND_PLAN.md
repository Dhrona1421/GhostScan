# GhostScan repository audit and implementation plan

**Audit date:** 2026-12-11
**Audited revision:** `e0564be` (current branch at audit start)
**Scope:** tracked backend, frontend, migrations, deployment files, tests, and documentation; static review plus the baseline test/build/dependency checks below. This is not a penetration test or a production certification.

## Executive summary

GhostScan is an existing Next.js 14 / TypeScript application backed by FastAPI, SQLAlchemy, PostgreSQL, Celery, and Redis. It already has useful project, organization, project-membership, inventory, reporting, and visualization code. Preserve that work; do not replace it with mock UI. The current release must remain **fail-closed for outbound scanning**: an authorization checkbox is not a target allowlist, the legacy recon helpers perform unpinned outbound requests, and scan submission currently returns 503 while the worker rejects queued jobs.

The most urgent gaps are (1) authentication/session lifecycle and abuse controls, (2) report-file path and data-export handling, (3) deployment defaults and missing referenced files, and (4) incomplete product claims/data history. Organization membership is not tenant isolation; platform admins remain global and legacy projects can be unassigned. Findings, scope management, persistent asset history, alerts, scheduled monitoring, and several requested UI workflows are not implemented.

## Repository map and current behavior

- `ghostscan/backend/app`: FastAPI routes, SQLAlchemy models, Pydantic schemas, services, Celery worker, bootstrap/seed CLIs, and pytest tests.
- `ghostscan/backend/alembic`: frozen legacy baseline plus additive bootstrap, organization, membership, project mapping, and invitation revisions. Fresh installs should use Alembic; development startup still calls `create_all()`.
- `ghostscan/frontend/src/app`: landing, dashboard, projects/project detail, graph, reports, settings, organizations, login, and registration pages. Shared shell, membership controls, API client, auth store, types, Tailwind, and global CSS live under `components`, `lib`, and `styles`.
- `ghostscan/docker-compose.yml`: development topology for PostgreSQL, Redis, API, worker, and Next.js. Backend/worker run as root in the current image; Compose currently publishes PostgreSQL and Redis ports and hardcodes their development credentials.
- `docs`: threat model, migration/deployment notes, organization/project sharing design, current status, and roadmap. These documents correctly warn against treating the organization registry as a tenant boundary, but the status counts and older baseline audit need continued maintenance.

### API surface inspected

`/api/v1` includes authentication (`register`, `login`, `refresh`, `me`), user/profile and role administration, organization/member/invitation flows, project CRUD/notes/organization assignment/ownership transfer, project member sharing, domain/host/generic-asset inventory, scan-job history/detail/cancel, network graph/timeline, project report generation/download, dashboard statistics, and admin activity-log listing. There is no findings API, formal scope API, alert service, bulk import, or persisted asset-change history.

### Data model reality

The current core model is `Project`, `Domain`, `Host`, `Technology` / `HostTechnology`, generic `Asset`, `ScanJob`, `Report`, and `ActivityLog`, plus users and partial organization/project membership tables. Domain/host/asset rows have first-seen/created timestamps but there is no observation/change-event model or removed-asset history. `Host.risk_level` and `Asset.risk_level` are inventory labels, **not verified findings**. There is no finding confidence/evidence/remediation model and no explainable posture score.

## Prioritized findings

| Priority | Area | Finding and impact | Safe direction |
|---|---|---|---|
| P0 | Recon / SSRF | `services/recon.py` resolves and connects independently, follows HTTP redirects, and has no approved-scope, resolved-IP, redirect, or DNS-rebinding controls. The API now returns 503 and `scan_execution_available()` is false in the worker. | Keep disabled until explicit per-project allowlists and a connection-time, destination-pinned transport are implemented and adversarially tested in the worker. Restart old workers during upgrades. |
| P0 | Reports | PDF path includes an unsanitized user-controlled title, report downloads trust the stored path, and API report output includes the internal `file_path`. CSV cells can also contain spreadsheet formulas. | Generate all formats under a canonical report directory with server-generated names; validate resolved paths on download; omit filesystem paths from public schemas; neutralize CSV formula cells. |
| P1 | Authentication | Access tokens default to eight hours; refresh tokens are reusable despite a newly returned token; there is no server-side session revocation/logout or refresh-reuse detection. Browser tokens are stored in `localStorage`, which increases XSS impact. | Short-lived access token, server-side refresh session with one-time rotation/reuse revocation, logout/session revocation, HttpOnly refresh cookie, and focused tests/migration. |
| P1 | Abuse controls | `Limiter` is registered, but no route has an explicit limiter decorator, so the apparent global rate limit is not a demonstrated control. Login has no account-level throttling. | Add explicit route limits plus account-keyed failed-login throttling; test 429/lockout behavior and document proxy/IP assumptions. |
| P1 | Authorization / tenancy | Project sharing and organization membership checks exist, with valuable regression tests, but global admins can access all projects, unassigned projects remain owner-accessible, and organization roles do not establish tenant isolation. Audit/activity is global. | Continue resource-by-resource authorization review; do not advertise or deploy as mutually untrusted multi-tenant SaaS until an explicit tenant cutover and cross-tenant suite pass. |
| P1 | Deployment | Compose points to missing `backend/.env`; README references missing `.env.example` files; frontend Dockerfile copies a missing `public/`; DB and Redis are host-published with default credentials; the browser API URL is hardcoded to `localhost`; containers run as root. | Provide complete examples, make internal services private, use same-origin API proxy, run images non-root, health-check/migrate in order, and test Compose. Keep this development topology clearly separate from production. |
| P2 | Dashboard / data semantics | Current charts use real API aggregates, but risk distribution is host risk labels rather than findings. There is no historical comparison, removed-asset tracking, posture score, or technology evidence/confidence model. Technology counts are catalog rows rather than observed-host counts. | Improve backend aggregates from persisted records; label inventory risk honestly; show first-seen data only where supported; never synthesize findings, history, or a posture score. |
| P2 | Inventory / graph | Inventory API paths are project-scoped but list-only and unpaginated; no unified asset explorer/profile exists. Graph exposes domain → host → technology relationships but has no search/filter/detail panel and can issue N+1 queries. | Add bounded/clear inventory views and enrich graph details only from stored relationships; cap or page large graph responses. |
| P2 | Job reliability | Scan execution remains safely disabled. Legacy worker design lacks reliable enqueue rollback, operational cancellation, scoped task revalidation, bounded retries/timeouts and robust task-state reconciliation. | Treat job lifecycle as incomplete; design these controls together with the scope transport rather than turning on the old worker. |
| P3 | Reporting / product | Reports are synchronous and summarize current inventory; no findings, historical changes, remediation, report templates, alerts, or downloadable CSV import are present. | Extend only when the underlying evidence models exist; avoid claims unsupported by stored data. |
| P3 | Supply chain / QA | No npm lockfile was tracked. `npm install` resolved 13 advisories (4 moderate, 8 high, 1 critical), including old pinned Next.js, Axios, and PostCSS versions. There are backend tests but no frontend component or browser E2E suite. | Pin a reviewed lockfile, upgrade affected dependencies compatibly, rerun build/audit, add frontend/security regression coverage. |

## Baseline verification (before implementation)

- Backend: `58 passed` using the checked-in pytest suite and SQLite fixtures. This does not cover PostgreSQL production operations, worker network behavior, tenant isolation, or end-to-end browser workflows.
- Frontend: `npm run build` passed on the existing code.
- Dependencies: first install produced 13 npm audit advisories; dependency upgrades and a committed lockfile are still required.
- Deployment: not yet run. Static inspection found required Compose env files absent and `frontend/public` absent, so the README's current Docker quick start is not reproducible as written; PostgreSQL/Redis are also exposed on host ports.
- No scan was run. The scan API/worker deny execution in this revision, and this audit made no network requests to targets.

## Phased implementation plan and acceptance gates

1. **Audit + truthful baseline (this increment):** keep this document and implementation status aligned with the code; record verified tests and unresolved work. Preserve the existing feature set.
2. **Security foundation (highest priority):** server-side session lifecycle/refresh rotation, short access TTL, login throttling, safe password byte limits, report path isolation/export hardening, explicit route limits, and deployment defaults. Add migrations and tests. Do not enable recon.
3. **Scope and worker design (separate security gate):** formal project allowlists and authorization evidence/expiry; canonical hostname validation; public resolved-address checks; pinned outbound connections; redirect revalidation; bounded concurrency/timeouts/rate; worker-side authorization recheck; task audit and fail-closed regression tests. Enable only after adversarial SSRF/rebinding tests and network-isolation review pass.
4. **Evidence-backed backend:** normalized inventory/provenance and change events; passive recon only through the reviewed transport; findings and remediation with confidence/evidence and history; reliable task state. Every schema change needs additive migrations and project-scope tests.
5. **Product UI:** design tokens, dark/light themes, responsive shell, dashboard charts from persisted records, asset explorer/profile, interactive evidence-only graph, findings/technology/scan views, clear empty/error states. Do not use mock dashboard data or imply missing history/findings exist.
6. **Reports / operations:** executive exports from evidence-backed models, alerts, audit explorer, scheduling, imports, backup/restore and production deployment documentation.
7. **Release gate:** run backend and frontend tests, dependency/secret audit, migration upgrade and restore tests, authorization/IDOR tests, browser workflows, container health and configuration checks. No production-ready claim until these are verified.

Every phase must leave scanning disabled unless its own scope-security acceptance gate passes. Update `docs/IMPLEMENTATION_STATUS.md` after each verified increment; separate implemented, partial, and missing features explicitly.

## Implementation update — 2026-12-11

The audit above is a snapshot of the pre-change revision (`e0564be`); the following records work applied afterward. This is a progress note, not a release approval.

| Area | Implemented in this branch | Verification | Still open |
|---|---|---|---|
| Authentication / sessions | 15-minute access tokens; server-side refresh sessions with rotation, replay revocation and logout; HttpOnly/SameSite Strict refresh cookie; login throttling and auth-route limits; in-memory browser access token | Focused API/session tests pass in SQLite | Auth migration is not applied to a live deployment DB; MFA, distributed rate-limit storage and browser security tests remain |
| Reports | UUID-named confined report paths, atomic writes, path-checked downloads, CSV formula escaping and inventory-only language | Report security tests pass | PostgreSQL/filesystem deployment behavior and production report operations remain unverified |
| Dashboard | Project-access-filtered counts, risk labels, technology association counts, inventory growth and recent activity from stored data | Dashboard aggregate test passes | No findings score, change history, alerting or historical scan execution |
| Inventory / graph | Project inventory explorer with manual generic-asset CRUD; graph shows bounded Domain → Host → Technology edges only from stored relationships, with search, filters and node metadata | Frontend lint/build pass; graph route has authorization, isolation, bounded-data and timeline tests | Inventory list endpoints remain unpaginated; findings and property/removal history are not modeled; no browser E2E |
| Dependencies / tooling | Tracked npm lockfile; Next 16 / React 19 and compatible chart/animation/command dependencies; ESLint flat config; modernized pinned FastAPI/Starlette/Pydantic/security/report dependencies; PyJWT + direct bcrypt | `npm audit` and `pip-audit` (requirements and active environment) report 0 known vulnerabilities; `pip check`, lint/build and backend tests pass | Browser automation and container/deployment verification remain separate gates; Next's lint plugins do not yet declare ESLint 10 compatibility, so ESLint 9 emits an upstream end-of-support notice |
| Container defaults / docs | Added env examples, Docker ignore files, lockfile-based frontend install, non-root container users, same-origin proxy wiring and local-only Compose port bindings | Static edits only | Docker/Compose and target-environment runtime were unavailable and remain unverified |
| Reconnaissance | Kept API and worker fail-closed; no target scans run | Existing deny/failure tests pass | Explicit scope, connection-time address pinning, redirect/DNS-rebinding/SSRF controls, worker rechecks and adversarial tests are required before any enablement |

Latest verification is summarized in `docs/IMPLEMENTATION_STATUS.md`. Passing automated checks do not establish production readiness. The immediate security priority remains the scope/worker transport gate; the immediate release-verification gaps include Docker/Compose, PostgreSQL migration application, and browser workflows.
