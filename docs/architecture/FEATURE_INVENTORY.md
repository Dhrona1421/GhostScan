# GhostScan feature inventory and repository audit

**Audit snapshot:** 2026-12-11, branch `arena/bda9bc98-ghostscan`, before the later scan-worker integration. This is a source-level audit plus the tests and static checks recorded below; it is not a penetration test, browser E2E run, PostgreSQL deployment test, or release certification. The scan-related capability rows below were refreshed for the bounded worker implementation and its restored hard-closed execution gate; unrelated repository findings remain from the audit snapshot. [Implementation status](../IMPLEMENTATION_STATUS.md) is authoritative for current behavior and verification.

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
| Scan submission and execution | A shared hard-closed gate blocks both API submissions and worker execution. The API validates project authorization and exact scope, audits the refusal, and returns 503 without creating a `ScanJob` or calling the broker; the project page shows history/cancellation only. The worker repeats target/project/scope checks and rejects queued tasks before claiming them or constructing `safe_transport.py`. The bounded downstream worker code uses only that transport (never legacy direct-network helpers), checks live cancellation/scope, persists size-limited stages and enforces a 60-second deadline. | SQLite/API tests verify zero job creation/enqueue and that the API remains closed even if its gate predicate is monkeypatched true. Worker gate tests verify rejection before transport. Synthetic downstream lifecycle tests use a fake transport and a test-only gate override; the transport suite covers DNS/IP policy, pinned HTTP/TLS, redirects and output bounds. Frontend lint/build pass. No target scan, real worker job, broker dispatch or controlled-service E2E has been run. Limits remain process-local; no egress firewall, distributed enforcement, independent review, adversarial DNS rebinding assessment or production verification exists. Port discovery/vulnerability probes are out of scope. |
| DNS/TLS/HTTP reconnaissance | The gated downstream worker code can persist bounded A/AAAA/CNAME/MX/NS/TXT/SOA evidence, TLS peer certificate/chain metadata, HTTP status/headers/title/timing/security-header indicators, and evidence/confidence technology signals into job summaries and existing inventory models. The hard-closed gate means current API/worker execution produces no new observations. | DNS/TLS observation history, CT/passive subdomain provider, and normalized evidence provenance are absent. No subdomain enumeration or active probing is supported. |
| Celery/Redis | Compose includes a worker and the downstream task code atomically claims jobs, rechecks current state/scope, supports cooperative cancellation/deadline, and persists bounded progress/results. The API does not enqueue; the worker rejects queued jobs at its closed gate. | Broker submission, worker execution, transactional outbox, reliable recovery/retry/lease, distributed deduplication, and verified Docker/Celery/Redis runtime have not been exercised. |
| Assets and inventory | Separate Domain, Host, Technology and generic Asset tables; manual asset add/remove; project explorer, filters/search in the client, graph and dashboard aggregates. | Tables overlap and are not normalized; no consistent deduplication/provenance, server-side pagination/sorting/filtering, bulk import, ownership field, relationship-backed detail route, or change/removal history. No new scan data is produced while the gate is closed. |
| Technology catalog | Bounded HTTP response fingerprinting produces evidence/confidence indicators; worker persists catalog name/category/version and keeps detailed evidence in the scan job summary. | The catalog model does not preserve evidence/confidence per observation. No version-signature corpus or calibrated confidence evaluation. |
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
- At the audit snapshot, the old README alternated between saying scan jobs execute passive probes and saying scans were unavailable; in that revision the API returned 503 and the worker returned before recon. The later bounded worker integration is described in the scan rows above.
- A project-level authorization checkbox and scope reference are attestations, not independently verified documents or proof of ownership.
- The database contains inventory risk labels but no findings. README references to “recon findings” or vulnerability assessment must be read as inventory-only unless validated Finding/Evidence models are added.
- Celery and Redis are configured, but the current API never calls the task queue and the worker gate rejects queued jobs. No live Redis/Celery dispatch or worker execution has been verified.
- The legacy README advertised “Docker Compose up in under a minute” and referenced a frontend `.env.example` that did not exist. Docker was unavailable; no Compose startup claim is verified.
- The graph and timeline are built from stored relationships and first-seen timestamps only; neither infers relationships nor tracks property changes/removals.
- At the audit snapshot the safe transport was isolated from the API/worker gate. Bounded worker code now references it, but the shared gate remains hard-closed; synthetic downstream tests use fake transport and do not prove adversarial DNS-rebinding/SSRF safety, distributed controls, egress isolation, or deployment safety.

## Audit and verification performed

Reviewed tracked and untracked source, docs and config for backend APIs/models/schemas/services/workers, Alembic revisions, frontend routes/components/API/auth state, Compose/Dockerfiles/env templates, dependency manifests, tests and security call sites. Baseline verification before the transport implementation: **97 backend tests passed**, frontend lint/build passed, Alembic reported `20261211_project_scopes` as head, and `git diff --check` passed. Docker and Docker Compose were not installed. The follow-up transport test suite is recorded in `docs/IMPLEMENTATION_STATUS.md` after final verification.

The implementation-status document is authoritative for the latest test counts and branch-specific verification. Passing these tests does not constitute a penetration test or production-readiness claim.
