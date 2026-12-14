# System architecture

## Current

Next.js browser client → versioned FastAPI routes → SQLAlchemy models / PostgreSQL; Celery/Redis infrastructure is configured; local filesystem holds reports. A project belongs to one user; admin can access all projects. JWT bearer tokens are persisted in browser localStorage. Reports are generated server-side. There is no tenant boundary. The bounded DNS/TLS/HTTP worker and pinned transport code is present, but the scan API returns 503 without creating a job and the worker rejects queued tasks before claim/transport construction pending independent security review. No live scan or worker job has been run; port discovery and vulnerability probing remain out of scope.

## Direction

Retain a modular monolith and existing data where practical. Separate policy, services, persistence and transport; introduce organizations and project membership with backend-enforced isolation before adding tenant-owned features. Scope decisions must be shared by API and workers, and a destination-pinned, redirect-aware transport must enforce decisions at connection time. Use migrations, audited state changes and explicit provider adapters. This is a target, not current behavior.
