# Roadmap

Work incrementally; do not interpret this list as completed functionality. Each phase requires API, UI, authorization, tests, migrations where needed, and matching documentation. Current status and verification are maintained in [implementation status](IMPLEMENTATION_STATUS.md).

The audit baseline and security/UI increments include session lifecycle/report safety, a database-backed dashboard, a bounded evidence-only graph, inventory explorer, an exact-host/time-bounded project scope registry with API/worker rechecks, and a standalone pinned transport with synthetic policy tests. The transport is not wired into the worker and has not had adversarial or deployment review; reconnaissance remains disabled. Persistent change history, validated findings, full tenant isolation, production deployment verification, and browser E2E remain open.

0. Audit baseline and reproduce deployment; establish reliable tests and migration baseline (partial; Docker/PostgreSQL deployment verification remains outstanding).
1. Secure bootstrap, session/auth hardening, permissions, tenant/project isolation, engagement and deny-by-default scope with connection-time controls, audit, design system (partial; session/UI foundations, project scope registry and an isolated pinned transport exist; transport integration, independent authorization verification and tenant isolation do not).
2. Scoped recon, asset deduplication and provenance, DNS/TLS, graph, notifications, evidence and reports (partial; the pinned transport has synthetic tests but is not integrated; current graph uses stored associations only, while scan execution and evidence/finding models remain unavailable).
3. Vulnerability ingestion, evidence-based matching, risk, findings and remediation.
4. Read-only AD collectors, inventory, relationships and evidence-backed posture.
5. Assessment workflow, notes, evidence, retesting and lab mode.
6. Read-only cloud and scoped web/API assessments.
7. Threat intelligence and evidence-backed compliance mappings.
8. Deterministic correlation and bounded relationship/path analysis.
9. Optional permission-filtered evidence-grounded AI.
10. Enterprise security review, operations, accessibility, CI, scalability and deployment.

Acceptance gates: relevant tests pass, migrations upgrade existing and fresh databases without data loss, security boundaries are exercised, workflows work end-to-end, deployment and docs are verified. Scanning remains disabled until its explicit security gates pass.
