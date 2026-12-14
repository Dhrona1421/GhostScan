# GhostScan repository audit and implementation plan

**Audit date:** 2026-12-11
**Audited revision:** `e0564be` (current branch at audit start)
**Scope:** tracked backend, frontend, migrations, deployment files, tests, and documentation; static review plus the baseline test/build/dependency checks below. This is not a penetration test or a production certification.

## Executive summary

GhostScan preserves an existing FastAPI/SQLAlchemy backend with PostgreSQL, Celery and Redis, and its frontend has been upgraded to Next.js 16 / TypeScript. It already has useful project, organization, project-membership, inventory, reporting, and visualization code. Preserve that work; do not replace it with mock UI. The current release must remain **fail-closed for outbound scanning**: an authorization checkbox or operator-supplied scope reference is not independent proof of authorization. A standalone, synthetic-tested pinned transport now exists but is not integrated into scan execution or independently reviewed; scan submission returns 503 and the worker rejects queued jobs.

The most urgent gaps are (1) authentication/session lifecycle and abuse controls, (2) report-file path and data-export handling, (3) deployment defaults and missing referenced files, and (4) incomplete product claims/data history. Organization membership is not tenant isolation; platform admins remain global and legacy projects can be unassigned. Findings, scope management, persistent asset history, alerts, scheduled monitoring, and several requested UI workflows are not implemented.

## Repository map and current behavior

- `ghostscan/backend/app`: FastAPI routes, SQLAlchemy models, Pydantic schemas, services, Celery worker, bootstrap/seed CLIs, and pytest tests.
- `ghostscan/backend/alembic`: frozen legacy baseline plus additive bootstrap, organization, membership, project mapping, and invitation revisions. Fresh installs should use Alembic; development startup still calls `create_all()`.
- `ghostscan/frontend/src/app`: landing, dashboard, projects/project detail, graph, reports, settings, organizations, login, and registration pages. Shared shell, membership controls, API client, auth store, types, Tailwind, and global CSS live under `components`, `lib`, and `styles`.
- `ghostscan/docker-compose.yml`: development topology for PostgreSQL, Redis, API, worker, and Next.js. The current unverified file requires secrets, authenticates Redis, keeps DB/Redis off published ports, and adds a migration prerequisite; it has not been run because Docker is unavailable.
- `docs`: threat model, migration/deployment notes, organization/project sharing design, current status, and roadmap. These documents correctly warn against treating the organization registry as a tenant boundary, but the status counts and older baseline audit need continued maintenance.

### API surface inspected

`/api/v1` includes authentication (`register`, `login`, `refresh`, `me`), user/profile and role administration, organization/member/invitation flows, project CRUD/notes/organization assignment/ownership transfer, project member sharing, domain/host/generic-asset inventory, scan-job history/detail/cancel, network graph/timeline, project report generation/download, dashboard statistics, and admin activity-log listing. There is no findings API, formal scope API, alert service, bulk import, or persisted asset-change history.

### Data model reality

The current core model is `Project`, `Domain`, `Host`, `Technology` / `HostTechnology`, generic `Asset`, `ScanJob`, `Report`, and `ActivityLog`, plus users and partial organization/project membership tables. Domain/host/asset rows have first-seen/created timestamps but there is no observation/change-event model or removed-asset history. `Host.risk_level` and `Asset.risk_level` are inventory labels, **not verified findings**. There is no finding confidence/evidence/remediation model and no explainable posture score.

## Prioritized findings

| Priority | Area | Finding and impact | Safe direction |
|---|---|---|---|
| P0 | Recon / SSRF | API/worker scan gates are fail-closed. `safe_transport.py` contains a standalone destination-pinned DNS/HTTP/TLS implementation with synthetic tests and bounded process-local controls; `recon.py` delegates through it. The transport is not used by scan execution and has no adversarial DNS-rebinding environment or independent review. | Keep disabled. Before integration, complete authorization and scope review, controlled-service E2E, distributed controls, egress policy, adversarial SSRF/rebinding tests, cancellation/timeout handling and independent security review. Restart old workers during upgrades. |
| P0 | Reports | PDF path includes an unsanitized user-controlled title, report downloads trust the stored path, and API report output includes the internal `file_path`. CSV cells can also contain spreadsheet formulas. | Generate all formats under a canonical report directory with server-generated names; validate resolved paths on download; omit filesystem paths from public schemas; neutralize CSV formula cells. |
| P1 | Authentication | Access tokens default to eight hours; refresh tokens are reusable despite a newly returned token; there is no server-side session revocation/logout or refresh-reuse detection. Browser tokens are stored in `localStorage`, which increases XSS impact. | Short-lived access token, server-side refresh session with one-time rotation/reuse revocation, logout/session revocation, HttpOnly refresh cookie, and focused tests/migration. |
| P1 | Abuse controls | `Limiter` is registered, but no route has an explicit limiter decorator, so the apparent global rate limit is not a demonstrated control. Login has no account-level throttling. | Add explicit route limits plus account-keyed failed-login throttling; test 429/lockout behavior and document proxy/IP assumptions. |
| P1 | Authorization / tenancy | Project sharing and organization membership checks exist, with valuable regression tests, but global admins can access all projects, unassigned projects remain owner-accessible, and organization roles do not establish tenant isolation. Audit/activity is global. | Continue resource-by-resource authorization review; do not advertise or deploy as mutually untrusted multi-tenant SaaS until an explicit tenant cutover and cross-tenant suite pass. |
| P1 | Deployment | Earlier audit found missing env examples, public DB/Redis ports, default credentials, browser localhost URLs and root containers. Current files add env examples, same-origin proxy, non-root images, required Compose secrets, authenticated/private Redis/DB, and migration ordering; Compose remains untested. | Validate YAML/interpolation, builds, runtime permissions, database migrations, health checks and networking in a Docker-enabled environment. Keep development topology separate from production. |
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
3. **Scope and worker design (separate security gate):** review the exact-host registry and the standalone pinned transport; independently validate authorization evidence; integrate a current-scope callback through the entire worker lifecycle; verify cancellation, retries and persistence; add cluster-wide controls and egress isolation; then run controlled-service E2E and adversarial SSRF/rebinding tests plus independent security review. Keep the existing API/worker gate closed until all gates pass.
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
| Container defaults / docs | Added env examples, Docker ignore files, lockfile-based frontend install, non-root container users, same-origin proxy wiring, required local Compose secrets, authenticated/private DB and Redis, and migration ordering | Generic YAML parse and static topology assertions pass | Docker/Compose CLI and target-environment runtime were unavailable; interpolation/schema validation, image build, migration behavior and runtime remain unverified |
| Reconnaissance | Exact-host/time-bounded scope records; fail-closed API/worker rechecks; standalone DNS/IP-pinned HTTP/TLS transport with scoped redirects, bounds and evidence metadata; scan API never queues | Scope/API/worker no-network tests and synthetic transport tests pass; see current counts in implementation status | Transport is not integrated into the worker; no independent authorization verification, cluster-wide controls, egress filtering, adversarial DNS-rebinding environment, controlled-service E2E or independent security review |

Latest verification is summarized in `docs/IMPLEMENTATION_STATUS.md`. Passing automated checks do not establish production readiness. The immediate security priority remains the scope/worker transport gate; the immediate release-verification gaps include Docker/Compose, PostgreSQL migration application, and browser workflows.

## Follow-up increment — exact-host scope registry (branch from `e201bfb`)

- Added `project_scopes` with one canonical exact hostname, operator-supplied authorization reference, explicit per-host attestation, timezone-aware expiry, create/revoke actor metadata, and a partial unique index preventing duplicate unrevoked host entries.
- Added project-authorized list/add/revoke APIs, transactional audit events, a project detail scope manager, and automatic revocation when project authorization is withdrawn or the project leaves the active state.
- Scan API requests now reject malformed/out-of-scope names and remain unavailable for in-scope names. Workers reload project authorization and exact unexpired scope before the hard-disabled transport gate. No scan job is enqueued and no target network traffic is made.
- The scope reference is not proof of legal authorization. A separate transport now validates every A/AAAA answer, pins HTTP/TLS to checked public IPs, rechecks exact scope around redirects and connections, bounds response/observation sizes and time, and applies process-local controls. Its synthetic suite does not establish adversarial DNS-rebinding/SSRF safety, distributed limits, egress isolation or a security review; it is not integrated into the worker. Do not turn on `scan_execution_available()`.
- Migration `20261211_project_scopes` and SQLite API/worker tests are added. PostgreSQL behavior and real-browser workflow remain unverified. Current backend/frontend verification counts are in `docs/IMPLEMENTATION_STATUS.md`.
