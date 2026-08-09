# GhostScan V1.0.0

A reconnaissance dashboard for **authorized security assessments and lab environments**. GhostScan helps you discover, organize, and visualize information about assets you own or are explicitly authorized to assess — domains, subdomains, IPs, DNS records, TLS certificates, HTTP headers, and technology fingerprints.

**GhostScan intentionally does not include exploit execution, credential attacks, or any functionality designed to compromise systems.** Every scan job runs only passive, standard-protocol techniques (DNS resolution, a normal TLS handshake, a normal HTTP GET), and every project requires an explicit authorization confirmation before any scan can be queued — enforced server-side, not just in the UI.

---

## Screenshots / What it looks like

- **Landing page** — dark cyberpunk hero with neon green/cyan/purple accents, glassmorphism cards, Framer Motion entrance animations.
- **Dashboard** — animated stat cards (Projects / Assets / Hosts / Domains), a technology bar chart and risk-level pie chart (Recharts), recent scan activity feed.
- **Project detail** — launch a scan against an in-scope target, watch progress bars update live (polled every 4s), browse discovered domains and hosts with tagged technologies.
- **Network graph** — React Flow diagram of Domain → Host → Technology relationships, pannable/zoomable with a minimap.
- **Reports** — generate HTML / PDF / JSON / CSV exports per project and download them.
- **Command palette** — `⌘K` / `Ctrl+K` anywhere in the authenticated app for quick navigation.

(No static mockup images are included in this delivery — run the app locally with `docker compose up` to see it live in under a minute.)

---

## Tech Stack

| Layer | Tech |
|---|---|
| Backend | Python, FastAPI, SQLAlchemy 2.0, PostgreSQL, Alembic |
| Background jobs | Celery + Redis |
| Frontend | Next.js 14 (App Router), React, TypeScript, Tailwind CSS |
| Visualization | React Flow (network graph), Recharts (charts) |
| Animation | Framer Motion |
| Auth | JWT (access + refresh), role-based access control (admin / analyst / viewer) |
| Reporting | Jinja2 (HTML), WeasyPrint (PDF), native JSON/CSV export |
| Deployment | Docker, Docker Compose |

---

## Project Structure

```
ghostscan/
├── backend/
│   ├── app/
│   │   ├── api/routes/       # auth, users, projects, assets, scans, graph, reports, dashboard, activity
│   │   ├── core/              # config, database session, security (JWT/hashing), deps (RBAC)
│   │   ├── models/            # SQLAlchemy ORM models (User, Project, Domain, Host, Technology, Asset,
│   │   │                      #   ScanJob, Report, ActivityLog)
│   │   ├── schemas/           # Pydantic request/response schemas
│   │   ├── services/          # audit logging, passive recon helpers, report rendering
│   │   ├── workers/           # Celery app + scan job task
│   │   ├── templates/         # Jinja2 HTML report template
│   │   ├── tests/             # pytest suite (auth, authorization gating, dashboard stats)
│   │   ├── seed.py            # example data seeder
│   │   └── main.py            # FastAPI app entrypoint
│   ├── alembic/                # migration scaffolding
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── app/                # Next.js App Router pages (landing, login, register, dashboard,
│   │   │                       #   projects, projects/[id], graph, reports, settings)
│   │   ├── components/         # Sidebar, AuthenticatedShell, StatCard, CommandPalette
│   │   ├── lib/                 # axios client, zustand auth store, shared TS types
│   │   └── styles/              # global cyberpunk theme CSS
│   ├── tailwind.config.js       # neon green/cyan/purple theme tokens
│   ├── package.json
│   └── Dockerfile
├── docker-compose.yml
└── README.md
```

---

## Quick Start (Docker Compose)

**Requirements:** Docker + Docker Compose installed.

```bash
git clone <this-repo>
cd ghostscan

# Backend env
cp backend/.env.example backend/.env
# Edit backend/.env and set a real SECRET_KEY before any real use

# Frontend env (optional — defaults work for local Compose)
cp frontend/.env.example frontend/.env.local

# Build and start everything: Postgres, Redis, FastAPI, Celery worker, Next.js
docker compose up --build
```

Once containers are healthy:

- Frontend: http://localhost:3000
- Backend API: http://localhost:8000
- Interactive API docs (Swagger): http://localhost:8000/docs
- Alternative API docs (ReDoc): http://localhost:8000/redoc

### Seed example data (optional but recommended for a first look)

```bash
docker compose exec backend python -m app.seed
```

This creates an admin user and a demo project with sample domains/hosts/technologies so the dashboard isn't empty on first load.

- **Email:** `admin@ghostscan.local`
- **Password:** `ChangeMe123!`

> The very first account you register through the UI (or `/api/v1/auth/register`) also automatically becomes an admin — every account after that defaults to `viewer` and must be promoted by an admin via `PATCH /api/v1/users/{id}/role`.

---

## Local Development (without Docker)

**Backend:**
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then point DATABASE_URL at a local Postgres, or use sqlite for a quick spin
uvicorn app.main:app --reload
```

**Celery worker** (needs Redis running locally):
```bash
cd backend
celery -A app.workers.celery_app worker --loglevel=info
```

**Frontend:**
```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

**Run the backend test suite:**
```bash
cd backend
pytest
```
The tests use an in-memory SQLite database via fixtures in `app/tests/conftest.py`, so no external DB is required to run them.

---

## Database Schema (high level)

- **users** — email, hashed password, role (admin/analyst/viewer), active flag
- **projects** — name, description, status (active/archived/completed), `authorization_confirmed` flag + note, owner
- **project_notes**, **screenshots** — freeform notes and uploaded screenshots per project
- **domains** — name, root/child relationship, DNS records (JSON), SSL certificate info (JSON)
- **hosts** — IP, hostname, open ports (JSON), HTTP headers (JSON), web server banner, risk level
- **technologies** + **host_technologies** — deduplicated per-project technology list, many-to-many with hosts
- **assets** — a lightweight unified inventory row (domain/subdomain/ip/url/service) with tags and risk level
- **scan_jobs** — scan type, status, target, progress %, result summary (JSON), timestamps
- **reports** — generated report metadata + file path (HTML/PDF/JSON/CSV)
- **activity_logs** — append-only audit trail of user actions (login, project create/delete, scan queued, report generated, ...)

All tables are created automatically on backend startup for local/dev convenience (`Base.metadata.create_all()`). For a real deployment, generate and run Alembic migrations instead:

```bash
cd backend
alembic revision --autogenerate -m "init"
alembic upgrade head
```

---

## API Overview

Full interactive documentation is auto-generated by FastAPI at `/docs` and `/redoc`. Key route groups (all under `/api/v1`):

| Route | Purpose |
|---|---|
| `POST /auth/register`, `/auth/login`, `/auth/refresh`, `GET /auth/me` | Authentication |
| `GET/POST/PATCH/DELETE /projects` | Project CRUD, archive |
| `POST /projects/{id}/notes` | Project notes |
| `GET/POST /projects/{id}/domains`, `/hosts`, `/assets` | Asset inventory |
| `GET/POST /projects/{id}/scans`, `POST /projects/{id}/scans/{job_id}/cancel` | Scan job lifecycle |
| `GET /projects/{id}/graph/network`, `/timeline` | Visualization data |
| `GET/POST /projects/{id}/reports`, `GET .../{report_id}/download` | Reporting |
| `GET /dashboard/stats` | Aggregated dashboard metrics |
| `GET /activity` | Audit log (admin only) |
| `GET/PATCH /users`, `/users/me`, `/users/{id}/role` | User management |

---

## Security Notes

- Passwords hashed with bcrypt (via passlib).
- JWT access + refresh tokens; access tokens carry the user's role for fast authorization checks.
- Role-based access control on every mutating route (`require_analyst_or_admin`, `require_admin`).
- Rate limiting via `slowapi` (default 100 req/min, configurable).
- Security response headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`).
- Append-only audit log for logins, project changes, scan jobs, and report generation.
- **Authorization gating is enforced in the backend**, not just the UI: `POST /projects` requires `authorization_confirmed: true`, and the Celery scan task re-checks the owning project's authorization flag before running anything — a scan cannot be triggered by bypassing the frontend.
- Recon logic (`app/services/recon.py`) is deliberately limited to passive/standard-protocol operations: DNS lookups, a normal TLS handshake to read the presented certificate, and a normal HTTP GET to read response headers. There is no port sweep, brute force, or exploit logic anywhere in the codebase.

---

## What's Implemented vs. Scaffolded

This is a real, working full-stack application, not a mockup — but given the scope of the original spec, a few items are intentionally simpler than a multi-week production build would be, and are good next extensions:

- **Technology fingerprinting** uses a small illustrative signature set based on response headers (`detect_technologies` in `recon.py`). A production version would plug in a fuller signature database (e.g. Wappalyzer-style rules).
- **Subdomain enumeration** (`ScanType.SUBDOMAIN_ENUM`) is modeled in the schema/enum but not yet wired to a concrete passive source (e.g. certificate transparency logs) — the `run_scan_job` task currently implements DNS lookup, SSL inspection, HTTP fingerprint, and combines them under "Full Recon."
- **Domain relationship / technology graphs** beyond the network graph, and the discovery **timeline UI**, have working API endpoints (`/graph/network`, `/graph/timeline`) but only the network graph has a dedicated frontend page — timeline/tech-graph views are a straightforward addition using the same endpoints.
- **Notifications center** has a placeholder icon in the sidebar; there's no backend-driven notification stream yet (the `activity_logs` table is the natural backing store to wire up).
- **Screenshot upload** has a model (`Screenshot`) but no upload endpoint/UI yet.
- Tests cover auth, authorization gating, and dashboard stats as a foundation — extending coverage to the scan/report/graph routes is the natural next step.

---

## License

Provided as-is for portfolio and authorized security-assessment use.
