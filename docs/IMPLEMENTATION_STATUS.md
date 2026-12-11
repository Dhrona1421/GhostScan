# Implementation status

Updated 2026-12-11. GhostScan is **not production-ready**. This document distinguishes code that exists from behavior that has been verified. Reconnaissance remains disabled; no target scan was run.

## Capability status

| Area | Implemented | Verification | Still incomplete / risk |
|---|---|---|---|
| Reconnaissance safety gate | API refuses new scan execution; worker rejects queued/running work before legacy helpers | Existing API/worker deny-path and failure tests pass | No formal per-project allowlist, DNS/address pinning, redirect validation, SSRF/rebinding protection, or worker-side scope engine. Do not enable scans. Restart legacy workers when deploying the fail-closed safeguard. |
| Authentication | 15-minute access tokens; server-side refresh sessions; rotating HttpOnly/SameSite Strict cookie; replay revocation, logout, login throttling; direct bcrypt and PyJWT | SQLite API/session tests pass, including password-byte limits and rotation/reuse | New auth-session migration is tested on SQLite but not applied to a live deployment DB. No MFA or browser security/E2E review. |
| Rate limiting | Explicit limits on authentication routes and account-keyed failed-login throttling | Auth regression tests pass | Default storage is process-local memory; configure and test shared storage, proxy/IP behavior, alerting and operations before multi-process deployment. |
| Reports | UUID output names, atomic writes, path-confined downloads, CSV formula escaping, inventory-only report wording | Report security tests pass | No findings/evidence reports; PDF and filesystem behavior not tested in target container/production storage. |
| Dashboard | Project-access-filtered metrics, inventory labels, observed technology associations, growth/first-seen series and recent activity from database queries | Populated SQLite API test passes | No validated finding score, removed-asset history, scheduled monitoring or alert service. |
| Inventory | Responsive project explorer for stored domains, hosts and generic assets; manual generic-asset add/remove; DNS/TLS/HTTP/technology/profile metadata | Frontend TypeScript build and lint pass | Lists are not paginated; values from separate tables are not normalized/deduplicated; property-change/removal history and evidence-backed findings are not modeled. |
| Relationship graph | Bounded API response and client layout; only stored domain-parent, host-domain and host-technology links; search, filters and metadata panel | Graph relationship, project-access, cross-project isolation, limit and first-seen timeline tests pass; frontend build/lint pass | No inferred ownership/hosting edges; graph is not a findings graph; no browser E2E or large PostgreSQL performance test. |
| Authorization / tenancy | Resource-level project checks and existing project-member flows | Cross-user, project-membership and isolation tests pass | Organization membership is not a tenant boundary; platform admins remain global and legacy/unassigned project behavior persists. Not suitable for mutually untrusted SaaS tenants. |
| UI / dependencies | Dark/light tokens, responsive shell, data-backed dashboard, inventory explorer and graph; lockfile; React 19 toolchain | `npm ci`, lint, build and npm audit passed; see latest result below | No automated browser/component suite. The Next lint plugins do not yet declare ESLint 10 peer support, so ESLint 9.39.5 is retained for compatibility; npm emits an upstream end-of-support warning. A lint exception remains for the React `set-state-in-effect` rule used by existing async loading effects. |
| Deployment | Env examples, Docker ignore files, non-root Docker users, lockfile-based frontend image install, same-origin API proxy, local-only Compose port bindings | Static review only | Docker/Compose is not installed here; image build, health checks, migrations, volume ownership, PostgreSQL/Redis TLS, backup/restore and target-host behavior are unverified. Compose remains development-only. |

## Latest verification in this branch

- Backend: **69 passed, 0 failed** using Python 3.11 and SQLite fixtures (`.venv/bin/python -m pytest -q`). No pytest warnings in the latest run.
- Frontend: `npm ci` completed; `npm run lint` passed; `npm run build` passed on Next.js 16.5.1 / React 19.3.1 with TypeScript checking. The install emitted an upstream deprecation notice for ESLint 9.39.5; ESLint 10 currently conflicts with the peer ranges of the Next-configured plugins.
- JavaScript dependencies: `npm audit` reported **0 vulnerabilities**.
- Python dependencies: `pip-audit -r requirements.txt` and the active virtual-environment audit reported **no known vulnerabilities**; `pip check` found no broken requirements. The pre-upgrade pinned set had 62 advisory entries across 9 packages; vulnerable pins were upgraded, `python-jose` was replaced with PyJWT, and Passlib was removed in favor of bcrypt directly.
- Database migrations: SQLite migration tests pass, including the additive `20261211_auth_sessions` revision. No deployment database was migrated in this pass.
- Docker: unavailable (`docker: command not found`); Dockerfiles and Compose were not built or run.
- Live API smoke: through the running Next same-origin rewrite, registration/login/`/auth/me`/dashboard returned 201/200/200/200; refresh/logout returned 200/204, then access and refresh correctly returned 401 after revocation. This was an HTTP smoke test, not browser E2E.
- Browser: no browser automation/E2E was available. A production build and HTTP smoke are not equivalent to checking responsive layouts, keyboard interactions, cookie behavior in a real browser, or the live API in browser context.

## Next priorities

1. Implement the separate scope/worker transport security gate: explicit project allowlists and authorization evidence; canonical hostname checks; resolve and reject unsafe/private addresses; pin outbound connections; revalidate redirects; cap timeout/concurrency/rate; re-check scope in workers; adversarially test SSRF, DNS rebinding and failure paths. Keep scans disabled until all gates pass.
2. Apply and verify the auth migration on a disposable PostgreSQL instance; test rollback/restore and Redis-backed rate limits. Do not blindly stamp or upgrade existing databases; follow [migration guidance](deployment/MIGRATIONS.md).
3. Add normalized inventory provenance/change events and evidence-backed findings with confidence/remediation before exposing historical posture or vulnerability claims.
4. Add browser E2E, accessibility testing, frontend tests, PostgreSQL/worker integration and Docker/Compose verification. Record outcomes before considering deployment.
5. Complete tenant isolation and audit visibility before supporting mutually untrusted organizations.

See the [audit and prioritized plan](architecture/UPGRADE_AUDIT_AND_PLAN.md), [threat model](architecture/THREAT_MODEL.md), and [production configuration guide](deployment/PRODUCTION_CONFIGURATION.md). Passing current checks does not establish production readiness.
