# GhostScan feature inventory and repository audit

**Audit snapshot:** 2026-12-11, branch `arena/bda9bc98-ghostscan`, with the current working-tree changes. This is a source-level audit plus the tests and static checks recorded below; it is not a penetration test, browser E2E run, PostgreSQL deployment test, or release certification. The active worker/API scan gate remains closed.

Status meanings:

1. **Fully implemented and tested** — the bounded behavior stated in the row exists and has focused automated coverage. This does not imply that a whole product area or deployment is production-ready.
2. **Partially implemented or broken** — useful code exists, but a material part of the stated workflow, integration, verification, or security boundary is missing.
3. **Not implemented** — no working end-to-end feature exists in the current codebase.

## 1. Fully implemented and tested (bounded capabilities)

| Capability | Evidence and boundary |
|---|---|
| Public registration and local first-admin bootstrap | Registration creates viewers only; bootstrap is an interactive local command, blocks existing administrators/duplicate setup, and records an audit event. SQLite API/service tests cover these invariants. No recovery command or MFA is provided. |
| Refresh-session lifecycle | Short-lived access JWTs, server-side refresh-session hashes, one-time refresh rotation, replay revocation, logout, HttpOnly/SameSite refresh cookie, account lockout and auth-route limits. SQLite tests exercise rotation, replay, logout and throttling. PostgreSQL concurrency and real-browser cookie behavior remain unverified. |
| Project-scoped access checks | Project owner/editor/viewer paths and selected cross-project object references have regression tests. Platform administrators are global; this is not tenant isolation. |
| Exact-host scope registry | Canonical IDNA hostname records, per-host operator attestation/reference, expiry, revocation, partial uniqueness for unrevoked grants, project access checks, audit events and worker/API scope rechecks. SQLite migration and API tests cover behavior. This records an operator claim; it is not independently verified legal authorization. |
| Report path and CSV export safety | Report paths are confined, output writes are atomic, download paths are rechecked and CSV formula-prefixed cells are escaped. Focused tests cover traversal/symlink and CSV behavior. PDF rendering and target filesystem behavior are not verified. |
| Data-backed dashboard and bounded relationship graph | Dashboard aggregates query stored project-accessible records; graph edges come only from stored parent/domain/host-technology relations and responses are bounded. SQLite API tests cover aggregates, authorization, isolation and edge limits. No finding-risk score or inferred relationship is produced. |
| Basic workspace rendering | Existing login/register, project, inventory, graph, dashboard and report pages build; frontend lint and production build pass. This is not a browser accessibility or interaction test. |

## 2. Partially implemented or broken

| Capability | What exists | Remaining defect / verification gap |
|---|---|---|
| Scan submission and execution | Exact-host scope checks exist in API and worker. `safe_transport.py` contains bounded DNS collection, all-answer public-IP validation (oversized address RRsets fail closed; selected special-use ranges are denied), destination-pinned HTTP/TLS connections, SNI/hostname preservation, explicit redirect scope checks, redirect limits, header/body/TLS-chain/SAN caps, response metadata, evidence-bearing technology indicators, absolute observation deadlines, a two-slot process-local observation cap, and process-local per-host HTTP/TLS spacing. Synthetic resolver/network tests exercise policy behavior. | **No scan jobs are submitted or executed.** `scan_execution_available()` remains hard-disabled, API requests return 503 after scope validation, and workers stop before recon. The transport is not integrated with the task pipeline or end-to-end tested against controlled network services. Its limits are process-local, not cluster-wide; no egress firewall, independent security review, DNS rebinding adversarial environment, worker cancellation/recovery, or production verification exists. Keep scanning disabled. |
| DNS/TLS/HTTP reconnaissance | The isolated transport can collect A/AAAA/CNAME/MX/NS/TXT/SOA answers, TLS peer certificate/chain metadata, HTTP status/headers/title/timing/security-header indicators, and evidence/confidence technology signals. | Results are not persisted by a worker; DNS/TLS history is not modeled; CT/passive subdomain provider is absent. It has no end-to-end user workflow and is not an enabled feature. |
| Celery/Redis | Celery app and a scan task module exist; the task has status/progress fields and worker-side authorization checks. Compose now requires local credentials, authenticates Redis and removes database/Redis host ports. | The API does not enqueue work; no outbox, reliable retry/recovery, distributed deduplication, cancellation checkpoint, progress UI backed by a running task, or Docker worker integration test exists. Redis/Celery runtime is unverified. |
| Assets and inventory | Separate Domain, Host, Technology and generic Asset tables; manual asset add/remove; project explorer, filters/search in the client, graph and dashboard aggregates. | Tables overlap and are not normalized; no consistent deduplication/provenance, server-side pagination/sorting/filtering, bulk import, ownership field, relationship-backed detail route, or change/removal history. Scan data is not flowing into them. |
| Technology catalog | Header-based legacy detector and the new standalone evidence/confidence fingerprint helper. | The new helper is not connected to worker persistence. Existing model does not preserve the new evidence/confidence per observation. No version-signature corpus or calibrated confidence evaluation. |
| Authentication and RBAC | Admin/analyst/viewer roles, project membership, organization directory and invitation workflows, route dependencies, session revocation. | No password reset/MFA/account recovery, complete permissions matrix or tenant boundary. Global administrators and activity/report routes remain platform-wide. Some authorization is project-scoped, not organization-isolated. |
| Rate limiting | Auth routes use explicit limits; failed logins have account-level throttles; safe transport has per-process per-host request spacing and concurrency caps. Compose configures Redis-backed development storage. | Login account throttles and transport concurrency/rate controls are not proven cluster-safe. Trusted proxy/client-IP configuration, abuse monitoring, scan-creation limit and production Redis behavior need tests. |
| Dashboard and history | Database-backed counts, technology summaries, inventory-label distribution, growth from stored first-seen timestamps and recent activity. Timeline returns first-seen events. | No persistent observation-change events, removed asset detection, snapshots/comparison, finding or notification trends, success/failure history charts, project/date filters, or scheduled monitoring. |
| Attack-surface graph | Bounded React Flow visualization of stored Domain/Host/Technology associations with search and filters. | No IP/application/hosting relationship model, grouping, export, large-graph benchmarking, or browser test. Clicking does not navigate to a fully normalized asset-details route. |
| Reporting | HTML/PDF/JSON/CSV paths and report history metadata, project permission checks and inventory-only wording. | Reports omit findings/evidence/history and security posture; PDF and production storage/retention were not runtime-tested. |
| Frontend | Dark/light theme tokens, responsive pages and loading/error/empty states in core views; settings profile name can be saved and reports failures, while email and role are intentionally read-only. | There are no frontend unit, component, accessibility, or E2E suites. Findings, notifications, audit-log UI, user-management UI, historical comparison and complete asset details are absent. |
| Docker/deployment | Development Compose now uses required environment values, Redis auth, private DB/Redis network, no host DB/Redis ports, persistent volumes and a migration prerequisite service; Dockerfiles use non-root users. | Docker/Compose are unavailable in this environment. Images, interpolation, migrations, health checks, volume permissions, backup/restore, TLS, production reverse proxy and PostgreSQL behavior are unverified. No independently verified production Compose release exists. |
| Migrations | Additive Alembic chain through `20261211_project_scopes`; fresh SQLite migration tests pass. | PostgreSQL has not been run. Existing deployed DB adoption is manual/reviewed. Development `create_all()` remains convenience-only and must not be treated as an upgrade path. |

## 3. Not implemented

| Feature | Current status |
|---|---|
| Findings lifecycle | No Finding/Evidence/Assignment/History model or complete API; inventory risk labels are not vulnerabilities. |
| Notifications | No in-app notification records/preferences, event delivery, webhook, retry, or UI center. |
| Passive subdomain provider | `subdomain_enumeration` is modeled but no CT/DNS-intelligence provider, configuration, attribution, confidence, deduplication or API integration exists. No brute-force enumeration is provided. |
| Historical asset intelligence | No persisted DNS/TLS/HTTP/technology change events, asset removal/rediscovery, snapshots, timeline comparison, or evidence diff. |
| Full asset management | No unified normalized assets/provenance, bulk import, tags on all asset types, complete relationship tabs, or server-side pagination. |
| Vulnerability and risk analytics | No validated findings, remediation state, calibrated risk score, or finding trends. |
| Complete tenant isolation | Organization membership/assignment exists, but legacy unassigned projects and global-admin visibility remain; cross-tenant isolation is not claimed. |
| Password reset and MFA | No reset token/email workflow, MFA, recovery codes or identity-provider integration. |
| Production deployment verification | No verified production Compose/runtime, container scan, PostgreSQL deployment migration, Redis TLS/operations, browser E2E, backup/restore rehearsal or security sign-off. |
| Automated frontend E2E | No browser test harness or authenticated lifecycle test. |

## Repository findings and README discrepancies

- `ghostscan/frontend/package.json` pins Next.js 16.5.1 and React 19.3.1; the older `ghostscan/README.md` described Next.js 14 / unversioned React.
- Backend password hashing uses direct `bcrypt`, not Passlib as stated in the older README. `PyJWT` is used, not `python-jose`.
- The old README alternated between saying scan jobs execute passive probes and saying scans were unavailable. The source has **never executed scans in this working branch**; the API returns 503 and the worker returns before recon.
- A project-level authorization checkbox and scope reference are attestations, not independently verified documents or proof of ownership.
- The database contains inventory risk labels but no findings. README references to “recon findings” or vulnerability assessment must be read as inventory-only unless validated Finding/Evidence models are added.
- Celery and Redis are configured but not part of a verified end-to-end scan flow; a task module is not evidence that API requests enqueue or workers complete jobs.
- The legacy README advertised “Docker Compose up in under a minute” and referenced a frontend `.env.example` that did not exist. Docker was unavailable; no Compose startup claim is verified.
- The graph and timeline are built from stored relationships and first-seen timestamps only; neither infers relationships nor tracks property changes/removals.
- The safe transport implementation is currently isolated from the API/worker gate. Its controlled tests do not prove the worker, network namespace, DNS provider, remote service, or deployment is safe.

## Audit and verification performed

Reviewed tracked and untracked source, docs and config for backend APIs/models/schemas/services/workers, Alembic revisions, frontend routes/components/API/auth state, Compose/Dockerfiles/env templates, dependency manifests, tests and security call sites. Baseline verification before the transport implementation: **97 backend tests passed**, frontend lint/build passed, Alembic reported `20261211_project_scopes` as head, and `git diff --check` passed. Docker and Docker Compose were not installed. The follow-up transport test suite is recorded in `docs/IMPLEMENTATION_STATUS.md` after final verification.

The implementation-status document is authoritative for the latest test counts and branch-specific verification. Passing these tests does not constitute a penetration test or production-readiness claim.
