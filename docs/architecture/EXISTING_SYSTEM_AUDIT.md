# Existing system audit

Audit baseline: `0f57409b46f8ae2f549214975c3de37762a2f208`. Statuses describe the baseline unless stated otherwise. Static inspection covered the tracked repository layout, both READMEs, routes, models, schemas, services, worker, configuration, tests, migration scaffolding, frontend structure and deployment manifests. It is not a penetration test or a full runtime verification. See IMPLEMENTATION_STATUS for subsequent changes.

| Area | Classification | Evidence / limitation |
|---|---|---|
| Authentication | Partially implemented | `routes/auth.py` supports register/login/refresh; first public registrant is admin; refresh tokens remain reusable; no server-side logout, MFA, password reset or lockout. `deps.py` checks current database role. |
| Access control | Partially implemented | Three global roles and owner/admin project checks; no organizations, membership or tenant isolation. Do not deploy as a multi-tenant system. |
| Projects and notes | Partially implemented | CRUD, attestation and notes exist; no engagement, formal scope, exclusions or expiry. |
| Scope and outbound safety | Broken | Attestation is not target authorization. `recon.py` resolves/connects independently, follows redirects, and has no destination/SSRF protection. Scan submission and worker execution have now been disabled pending a safe replacement. |
| Scan jobs | Partially implemented | Celery job/status storage exists; cancellation doesn't stop a running task, enqueue failure may leave a queued record, and subdomain enumeration has no implementation. Existing execution is now disabled. |
| Inventory | Partially implemented | Domain, Host, Technology and generic Asset overlap; limited deduplication and no source history or provenance. Worker creates duplicate hosts. |
| Dashboard, graph, reports | Partially implemented | Database aggregations, network/timeline endpoints and HTML/PDF/JSON/CSV code exist. End-to-end output, report isolation and graph scale require verification; risk fields are inventory labels, not assessed findings. |
| Frontend | Partially implemented | Login, registration, project, dashboard, graph, report and settings pages exist. Tokens are in localStorage; several loads lack error handling, pagination or accessibility verification. Notification is a placeholder. |
| Audit | Partially implemented | ActivityLog stores selected events; not tenant-scoped, tamper-evident, comprehensive or guaranteed transactional with actions. |
| Migrations | Broken | Alembic scaffolding exists but no revisions; startup uses `create_all`, which cannot migrate existing tables. |
| Tests | Partially implemented | Baseline has five auth/project tests, no worker/security/e2e coverage. Baseline SQLite fixture failed across threads and startup attempted the configured DB; repaired in this change. |
| Deployment | Broken | Compose references absent backend `.env` and README references absent `.env.example` files; frontend Dockerfile copies absent `public`; Compose exposes DB/Redis with default credentials, containers run as root; no deployment test performed. |
| Secrets / security | Broken | Known default JWT secret and database credentials; publicly available first-admin registration; demo seed has a fixed password. Rate limiter registration exists, but effective enforcement requires verification. |
| V2 domains | Missing | Organizations, AD, formal findings/evidence/remediation, vulnerability intelligence, cloud, compliance, correlation, AI and associated APIs/UI are absent. |

## Dependencies and architecture

Retain FastAPI, SQLAlchemy, Pydantic, Celery and Next.js/React while interfaces remain useful; retain PostgreSQL/Redis for current topology. Alembic should be used after establishing a real baseline revision. Review dependency advisories and reproducibility before release: Python pins do not pin transitive dependencies; npm has no lockfile. Passlib/bcrypt compatibility needs an explicit tested pin or a planned password-hash migration; do not replace hashes without transparent verification/rehash. Review outdated frontend dependencies and replace only after compatibility and security assessment.

## Migration strategy

Back up and test restoration of existing PostgreSQL data and report files first. Capture the actual deployed schema, create and validate a baseline revision against both clean and representative existing databases, and stamp only databases proven equivalent. Add nullable tenant/ownership fields, backfill explicitly and verify counts and constraints before enforcing isolation. Preserve IDs and relationships; test upgrade and restore-based rollback on copies. `create_all` is not a migration strategy. No database changes are included in this increment.
