# GhostScan

> **Status: not production-ready.** GhostScan is an in-progress authorized-asset inventory workspace. Scan submissions and worker execution are hard-disabled pending independent security review: the API creates no job, and the worker rejects queued tasks before claim or transport construction. Bounded exact-host DNS/TLS/HTTP worker and transport code exists but has only synthetic test coverage; no target scan or real worker job has been run. Port discovery and vulnerability probes remain out of scope. A project authorization checkbox and exact-host authorization reference are operator attestations, not independently verified evidence. Do not deploy this as a mutually untrusted multi-tenant service.

The canonical repository guide is [`../README.md`](../README.md). See the [implementation status](../docs/IMPLEMENTATION_STATUS.md), [feature inventory](../docs/architecture/FEATURE_INVENTORY.md), [threat model](../docs/architecture/THREAT_MODEL.md), and [production configuration requirements](../docs/deployment/PRODUCTION_CONFIGURATION.md) for precise implemented/tested/incomplete distinctions.

## Current verified capabilities

- Viewer-only public registration, short-lived access tokens, rotating server-side refresh sessions, replay revocation, logout, login throttling and local one-time admin bootstrap.
- Project-scoped resource access, existing organization/project-member workflows, and an exact-host project scope registry with expiry, revocation and audit events. This is not tenant isolation.
- Database-backed project/dashboard aggregates and a bounded graph of stored relationships only.
- Inventory-only HTML, PDF, JSON and CSV reporting code with path confinement and CSV formula escaping. PDF/runtime behavior is not fully verified.
- A dark/light responsive workspace for existing projects, inventory, graph, reports and settings; analyst/admin users can add generic asset rows manually or import a bounded UTF-8 CSV.
- Project detail displays scan history and can cancel pre-existing queued/running rows. New submissions are disabled by both the API and worker gates; the API returns 503 without creating a job.
- A bounded exact-host DNS/TLS/HTTP worker and pinned transport implementation that uses no legacy direct-network helpers. Its downstream lifecycle tests use fake transports and a test-only gate override; execution remains disabled pending independent review.

The UI and API do not currently provide findings, vulnerability scoring, notifications/webhooks, passive CT subdomain discovery, persisted asset-change history, historical comparison, bulk import, production-grade tenant isolation or browser E2E.

## Development with Docker Compose

**Local development only.** PostgreSQL and Redis have no published host ports; Redis is authenticated; only the frontend and API use loopback host bindings. The config is not an egress-filtered or TLS-terminated production deployment. Generic YAML parsing/static assertions passed, but Docker and Compose were unavailable; interpolation/schema validation, builds, migrations and runtime behavior remain unverified.

```bash
cd ghostscan
cp .env.example .env
# Replace POSTGRES_PASSWORD, REDIS_PASSWORD and SECRET_KEY with fresh random values.
docker compose up --build
```

The `migrate` prerequisite runs Alembic before the API or worker starts. Then initialize the administrator interactively:

```bash
docker compose exec backend python -m app.bootstrap
```

Open <http://localhost:3000>; API documentation is local at <http://localhost:8000/docs>. Existing databases need a backup, schema review and the documented adoption process before migration; see [`../docs/deployment/MIGRATIONS.md`](../docs/deployment/MIGRATIONS.md).

## Development without Docker

Backend (Python 3.11+):

```bash
cd backend
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Set a fresh SECRET_KEY and configure DATABASE_URL.
alembic upgrade head
python -m app.bootstrap
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Frontend (Node.js 20.9+):

```bash
cd frontend
cp .env.local.example .env.local
npm ci
npm run dev
```

Set `GHOSTSCAN_API_PROXY_TARGET` to the backend's server-side URL. Browser API calls must remain same-origin through `/api/v1`; do not hardcode browser-facing `localhost` URLs in deployed builds.

Run verification:

```bash
# backend
cd backend
.venv/bin/python -m pytest -q
.venv/bin/alembic heads

# frontend, from another terminal
cd frontend
npm ci
npm run lint
npm run build
```

The backend suite uses SQLite fixtures; passing it does not establish PostgreSQL, Celery/Redis, browser, container, egress or production behavior.

## API and data boundaries

All API routes are under `/api/v1`. Existing route groups include authentication, users, projects, organizations/members/invitations, exact-host scope, inventory, scan history, graph/timeline, reports, dashboard and admin activity. `POST /projects/{id}/scans` returns 503 for supported, in-scope requests pending independent security review; it creates no job and cannot enqueue to Celery. The worker independently rejects queued tasks before claiming or constructing the transport. Project authorization and exact active-host scope are still checked first, and discovered hostnames do not gain authorization. The bounded worker implementation remains behind the hard-closed gate; no port discovery or vulnerability probing is integrated.

`POST /projects/{id}/assets/import` accepts a multipart UTF-8 CSV for static generic inventory rows. Use the provided page template: `asset_type,value` are required; `tags,notes,risk_level` are optional (`|` separates tags). The server enforces 1 MiB / 1,000-row limits, validates the complete file before writing, skips exact duplicate type/value pairs, and audits the import. This path never creates a scope or scan job and performs no DNS, HTTP, TLS, or other network action. It does not create Domain/Host observation records or graph edges.

`Host.risk_level` and `Asset.risk_level` are inventory labels. There is no persisted Finding/Evidence model. Graph edges are derived from stored associations; timeline entries are first-seen timestamps rather than property-change history. Reports summarize inventory and must not be represented as validated vulnerability assessments.

Self-registration creates a viewer. Run the interactive `app.bootstrap` command only on a trusted host for the initial administrator. Never put real secrets in Git or use the development Compose configuration in production.
