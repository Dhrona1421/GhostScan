# GhostScan

> **Security and deployment status:** GhostScan is an in-progress authorized-asset inventory and intelligence workspace, **not production-ready**. Scan submissions and worker execution are hard-disabled pending independent security review: the API returns 503 before creating a job, and the worker rejects queued tasks before claim or transport construction. Bounded exact-host DNS/TLS/HTTP worker and transport code exists, but has only synthetic test coverage; no target scan or real worker job has been run. Port discovery and vulnerability probes remain out of scope. A project authorization checkbox or operator-supplied scope reference is not independently verified authorization. Organization membership is not complete tenant isolation. See [implementation status](docs/IMPLEMENTATION_STATUS.md), the [feature inventory](docs/architecture/FEATURE_INVENTORY.md), the [threat model](docs/architecture/THREAT_MODEL.md), and [production configuration guidance](docs/deployment/PRODUCTION_CONFIGURATION.md).

GhostScan preserves the existing FastAPI/SQLAlchemy backend and Next.js frontend. It presents project-scoped inventory and stored first-seen/activity data for assets an operator is explicitly authorized to assess; it does not invent scan results, validated findings, asset-change history, or inferred relationships.

## Current capabilities

- Project and inventory APIs with resource-level project access checks, existing member/organization workflows, and audit events.
- Exact-host project scope records with IDNA canonicalization, explicit operator attestation, an authorization reference, expiry, revocation, and scan-denial audit events. References are not independently verified.
- Server-side refresh sessions with rotation, replay revocation, logout, short-lived access tokens, an HttpOnly refresh cookie, and login throttling. The additive auth-session and project-scope migrations must be applied to each deployment database before using these features.
- A database-backed dashboard for project, domain, host, technology, inventory-label, and activity aggregates.
- A project inventory explorer for stored domain, host, and generic asset rows, including manual generic-asset entry/removal, bounded CSV import, and honest empty states. CSV imports are static records only; they never create authorization scope or trigger network work.
- Project detail shows scan history and can cancel pre-existing queued/running rows. New submissions are disabled by the API and worker gates pending independent security review.
- A bounded relationship graph using only stored domain-parent, domain-host, and host-technology associations. It does not infer ownership, hosting, or vulnerability relationships.
- Inventory-oriented report generation/download with confined file paths and CSV formula-cell escaping. Reports do not contain validated vulnerability findings.
- Dark/light responsive workspace UI with search, filtering, loading/error/empty states, and clear distinctions between inventory labels and security findings.

The inventory page supports bounded CSV import for bulk entry of generic inventory rows when automated observations are unavailable. Download the template from the page; the required columns are `asset_type,value`, with optional `tags,notes,risk_level` (`tags` are separated by `|` within a cell). Imports are UTF-8, limited to 1 MiB and 1,000 data rows, validate fully before writing, and skip exact type/value duplicates. They do not create `Domain` or `Host` observations, authorization scope, scan jobs, or network traffic. The API endpoint is `POST /api/v1/projects/{project_id}/assets/import` using a multipart `file` field.

The graph and dashboard reflect records already in the database. Domain/host timestamps are first-seen/created timestamps only; property changes and removed-asset history are not modeled. Technology strings are indicators/catalog entries, not confirmed vulnerabilities.

## Reconnaissance safety boundary

The bounded worker implementation contains exact-host DNS lookup, TLS certificate inspection, HTTP metadata fingerprinting and their bounded combination (`full_recon`). Subdomain enumeration, port discovery, vulnerability probes and exploitation are not supported. **Execution is disabled:** after project authorization and exact-scope checks, the API returns 503 without creating a job; the worker repeats authorization/scope checks and rejects queued tasks before claiming them or constructing a transport. The project page therefore has no submission form; it retains history and cancellation for pre-existing rows. Worker lifecycle tests use fake transports and a test-only gate override; they do not dispatch a broker task or contact a target.

`ghostscan/backend/app/services/safe_transport.py` validates all A/AAAA answers (failing closed on oversized/truncated address sets), rejects non-global and selected special-use destinations, disables implicit redirects, validates explicit redirect targets against active exact-host scope, bounds response capture and TLS chain/SAN metadata, caps observations at two per process, and applies process-local per-host request spacing. Existing open-source dependencies (`dnspython`, `httpx`/`httpcore`, and `cryptography`) provide DNS, pinned transport and certificate parsing; no broad active scanner such as Nmap or Nuclei is integrated. Synthetic tests do not constitute adversarial DNS/network testing or an independent security review. Concurrency/rate limits are not cluster-wide, there is no egress firewall, controlled-service worker E2E is not verified, and authorization references are operator attestations rather than independently verified evidence. Restart all old workers when deploying updates. Do not treat this code as production-ready or as authorization to assess an unapproved target.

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

- `authorization_confirmed` and the exact-host scope record an operator acknowledgement/reference; they are not independent proof of authorization. They are necessary policy checks, not proof that a target is yours to assess.
- The bounded worker and pinned transport code are present, but API submissions and worker execution remain hard-disabled pending independent security review. No job is submitted by the API; no port discovery or vulnerability scanning is integrated.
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
