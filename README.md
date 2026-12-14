# GhostScan

> **Security and deployment status:** GhostScan is an in-progress authorized-asset inventory and intelligence workspace, **not production-ready**. Outbound reconnaissance remains disabled in the API and worker. A project authorization checkbox or operator-supplied scope reference is not independently verified authorization. A new scope-aware, destination-pinned transport has synthetic unit coverage, but it is not wired to the worker, independently reviewed, or verified in a deployment. Organization membership is not complete tenant isolation. See [implementation status](docs/IMPLEMENTATION_STATUS.md), the [feature inventory](docs/architecture/FEATURE_INVENTORY.md), the [threat model](docs/architecture/THREAT_MODEL.md), and [production configuration guidance](docs/deployment/PRODUCTION_CONFIGURATION.md).

GhostScan preserves the existing FastAPI/SQLAlchemy backend and Next.js frontend. It presents project-scoped inventory and stored first-seen/activity data for assets an operator is explicitly authorized to assess; it does not invent scan results, validated findings, asset-change history, or inferred relationships.

## Current capabilities

- Project and inventory APIs with resource-level project access checks, existing member/organization workflows, and audit events.
- Exact-host project scope records with IDNA canonicalization, explicit operator attestation, an authorization reference, expiry, revocation, and scan-denial audit events. References are not independently verified.
- Server-side refresh sessions with rotation, replay revocation, logout, short-lived access tokens, an HttpOnly refresh cookie, and login throttling. The additive auth-session and project-scope migrations must be applied to each deployment database before using these features.
- A database-backed dashboard for project, domain, host, technology, inventory-label, and activity aggregates.
- A project inventory explorer for stored domain, host, and generic asset rows, including manual generic-asset entry/removal and honest empty states.
- A bounded relationship graph using only stored domain-parent, domain-host, and host-technology associations. It does not infer ownership, hosting, or vulnerability relationships.
- Inventory-oriented report generation/download with confined file paths and CSV formula-cell escaping. Reports do not contain validated vulnerability findings.
- Dark/light responsive workspace UI with search, filtering, loading/error/empty states, and clear distinctions between inventory labels and security findings.

The graph and dashboard reflect records already in the database. Domain/host timestamps are first-seen/created timestamps only; property changes and removed-asset history are not modeled. Technology strings are indicators/catalog entries, not confirmed vulnerabilities.

## Reconnaissance safety boundary

**Do not enable scans.** The API rejects targets outside active exact-host scope and returns 503 for an in-scope request. Workers recheck current project authorization and exact, unexpired scope before refusing work; no job reaches a network helper. The standalone `app/services/safe_transport.py` validates all A/AAAA answers (and fails closed on oversized/truncated address sets), rejects non-global and selected special-use destinations, pins HTTP/TLS connections to checked IP literals while preserving Host/SNI, disables implicit redirects, and validates each explicit redirect against active scope. It bounds DNS/HTTP/TLS observation deadlines, response capture and TLS chain/SAN metadata; caps whole observations at two per process; and serializes same-host HTTP/TLS requests with process-local spacing. Synthetic tests cover mixed/private/special DNS answers, resolver rebinding after pinning, scope revocation during a connection, SNI/Host preservation, redirect denial/downgrade, deadlines, local concurrency/rate controls, bounded metadata and certificate parsing. The module is **not connected to the worker**, and synthetic tests do not constitute adversarial DNS/network testing or a security review. Its limits are not cluster-wide. Authorization references are not independently verified evidence, and there is no egress firewall. The project-scope registry rejects URLs, wildcards, IP literals, numeric IP shorthand, and common local-use names. Keep the API/worker gate closed until the complete job lifecycle, distributed controls, independent review and deployment verification are completed. Restart old workers when deploying the fail-closed safeguard.

## Technology

- **Backend:** Python, FastAPI, SQLAlchemy, Alembic, PostgreSQL, Celery, Redis.
- **Frontend:** Next.js 16, React 19, TypeScript, Tailwind CSS.
- **Visualizations:** Recharts charts and React Flow graph.
- **Authentication:** short-lived JWT access token plus server-side refresh session; refresh token is an HttpOnly cookie.
- **Exports:** HTML, PDF, JSON, and CSV report paths; report content is inventory-only today.

The frontend uses a committed npm lockfile. `npm ci` is the reproducible install path. Use Node.js 20.9 or later (the container files target Node 22). Backend requirements are pinned in `ghostscan/backend/requirements.txt`.

## Local development

### Backend

Use Python 3.11+ (the container image targets Python 3.12). From one terminal:

```bash
cd ghostscan/backend
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and replace the development `SECRET_KEY` with a freshly generated random value, for example:

```bash
python -c 'import secrets; print(secrets.token_urlsafe(48))'
```

The example uses a local SQLite database and local Redis URLs; Redis/Celery are not required to run API tests, but Redis is needed for the worker. Apply the additive schema migrations before starting the app:

```bash
alembic upgrade head
python -m app.bootstrap
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The bootstrap command interactively creates the initial administrator. Self-registration creates viewer accounts; it does not grant administrator privileges. Development startup also calls `create_all()` for convenience, but that is **not** a migration strategy.

### Frontend

In a second terminal:

```bash
cd ghostscan/frontend
cp .env.local.example .env.local
npm ci
npm run dev
```

Open <http://localhost:3000>. The browser uses the same-origin `/api/v1` path; Next.js proxies it to the backend using the server-side `GHOSTSCAN_API_PROXY_TARGET` from `.env.local`. Do not put a browser-facing `localhost` API URL into a deployed frontend. For a trusted remote development preview, set `NEXT_ALLOWED_DEV_ORIGINS` to the exact preview hostname (comma-separated only if needed); leave it empty for local development and do not use a broad wildcard. For a trusted preview gateway that consumes the standard `Authorization` header, see the carefully constrained preview notes in [production configuration](docs/deployment/PRODUCTION_CONFIGURATION.md).

The API's interactive development documentation is at <http://localhost:8000/docs>. Do not expose interactive API documentation publicly without a deliberate access policy.

### Docker Compose (development only)

The development Compose topology requires per-install database, Redis and application secrets. PostgreSQL and Redis have no published host ports and share an internal data network; Redis requires a password. Only the local frontend and API ports are bound to loopback. This is **not a production topology**: the app network is not egress-filtered and TLS terminates outside the Compose file. Generic YAML parsing and static topology assertions passed, but Docker/Compose were unavailable, so Compose interpolation/schema validation, image builds, migration startup and runtime permissions remain unverified.

```bash
cd ghostscan
cp .env.example .env
# Replace every REPLACE_* value with fresh random hex/secret values before startup.
# Example: python -c 'import secrets; print(secrets.token_hex(32))'
docker compose up --build
```

Compose runs the Alembic migration prerequisite before starting the API and worker. In another terminal, initialize the administrator:

```bash
docker compose exec backend python -m app.bootstrap
```

The frontend is at <http://localhost:3000>; the API docs are bound locally at <http://localhost:8000/docs>. Existing databases require the reviewed adoption procedure in [migration guidance](docs/deployment/MIGRATIONS.md); do not apply migrations blindly. For production, use the explicit configuration requirements in [production guidance](docs/deployment/PRODUCTION_CONFIGURATION.md); the development Compose file is not a substitute for a reviewed production deployment.

## Verification

From `ghostscan/backend`:

```bash
.venv/bin/python -m pytest -q
.venv/bin/python -m pip install pip-audit
.venv/bin/pip-audit -r requirements.txt
.venv/bin/python -m pip check
```

From `ghostscan/frontend`:

```bash
npm ci
npm run lint
npm run build
npm audit
```

The backend suite uses SQLite fixtures. Passing it does not prove PostgreSQL production behavior, browser end-to-end workflows, worker network safety, deployment health, or tenant isolation. The current branch has no frontend browser E2E suite. Check [implementation status](docs/IMPLEMENTATION_STATUS.md) for the latest results and limitations.

## Important product/data boundaries

- `authorization_confirmed` and the exact-host scope record an operator acknowledgement/reference; they are not independent proof of authorization. Scope is not scan enablement.
- The scope-aware transport implementation is currently unit-tested in isolation and is not called by the API/worker scan path.
- `Host.risk_level` and `Asset.risk_level` are inventory labels, not findings or verified risk scores.
- Findings with evidence, confidence, remediation, retest state, and history are not modeled.
- Inventory change/removal history, scheduled monitoring, alerts, and a complete multi-tenant boundary are not implemented.
- Organization membership does not automatically grant project access; project access remains resource-specific. Platform administrators retain global access.
- Reports summarize current inventory and must not be described as vulnerability assessments.

## Further documentation

- [Implementation status and verified/incomplete work](docs/IMPLEMENTATION_STATUS.md)
- [Feature inventory and repository audit](docs/architecture/FEATURE_INVENTORY.md)
- [Prioritized audit and upgrade plan](docs/architecture/UPGRADE_AUDIT_AND_PLAN.md)
- [Threat model and scan-safety requirements](docs/architecture/THREAT_MODEL.md)
- [Migration and existing-database adoption guide](docs/deployment/MIGRATIONS.md)
- [Production configuration guardrails](docs/deployment/PRODUCTION_CONFIGURATION.md)
- [Project organization assignment](docs/architecture/PROJECT_ORGANIZATION_ASSIGNMENT.md)
- [Project membership and backfill](docs/architecture/PROJECT_MEMBERSHIP_AND_BACKFILL.md)
