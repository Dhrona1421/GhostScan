# Roadmap

Work incrementally; do not interpret this list as completed functionality. Each phase requires API, UI, authorization, tests, migrations where needed, and matching documentation. Current status and verification are maintained in [implementation status](IMPLEMENTATION_STATUS.md).

The audit baseline and security/UI increments include session lifecycle/report safety, a database-backed dashboard, a bounded evidence-only graph, inventory explorer, and an exact-host/time-bounded project scope registry. Bounded pinned DNS/TLS/HTTP worker code exists with cancellation/deadline and bounded-persistence logic, but a hard-closed API/worker gate currently prevents submission and execution pending independent security review. API tests assert no job/enqueue; worker lifecycle tests use fake transports behind a test-only gate override. No live target scan or real worker job has been run. Port discovery, vulnerability probes, persistent change history, validated findings, full tenant isolation, and browser E2E remain out of scope or open.

0. Audit baseline and reproduce deployment; establish reliable tests and migration baseline (partial; Docker/PostgreSQL deployment verification remains outstanding).
1. Secure bootstrap, session/auth hardening, permissions, tenant/project isolation, engagement and deny-by-default scope with connection-time controls, audit, design system (partial; session/UI foundations, project scope registry, and a gated worker/transport implementation exist; independent authorization verification and tenant isolation do not).
2. Scoped recon, asset deduplication and provenance, DNS/TLS, graph, notifications, evidence and reports (partial; bounded DNS/TLS/HTTP worker logic is implemented but execution remains hard-disabled; no port/vulnerability probes, durable observation history, or evidence/finding models exist).
3. Vulnerability ingestion, evidence-based matching, risk, findings and remediation.
4. Read-only AD collectors, inventory, relationships and evidence-backed posture.
5. Assessment workflow, notes, evidence, retesting and lab mode.
6. Read-only cloud and scoped web/API assessments.
7. Threat intelligence and evidence-backed compliance mappings.
8. Deterministic correlation and bounded relationship/path analysis.
9. Optional permission-filtered evidence-grounded AI.
10. Enterprise security review, operations, accessibility, CI, scalability and deployment.

Acceptance gates: relevant tests pass, migrations upgrade existing and fresh databases without data loss, security boundaries are exercised, workflows work end-to-end, deployment and docs are verified. Keep API submissions and worker execution disabled until independent security review and all security acceptance criteria pass. Any later enablement remains limited to exact-host DNS/TLS/HTTP metadata; do not add port discovery or vulnerability probing.
