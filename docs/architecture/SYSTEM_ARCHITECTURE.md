# System architecture

## Current

Next.js browser client → versioned FastAPI routes → SQLAlchemy models / PostgreSQL; Celery consumes Redis jobs; local filesystem holds reports. A project belongs to one user; admin can access all projects. JWT bearer tokens are persisted in browser localStorage. Reports are generated server-side. There is no tenant boundary. Scan creation and legacy worker execution are disabled by this increment.

## Direction

Retain a modular monolith and existing data where practical. Separate policy, services, persistence and transport; introduce organizations and project membership with backend-enforced isolation before adding tenant-owned features. Scope decisions must be shared by API and workers, and a destination-pinned, redirect-aware transport must enforce decisions at connection time. Use migrations, audited state changes and explicit provider adapters. This is a target, not current behavior.
