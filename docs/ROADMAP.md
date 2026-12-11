# Roadmap

Work incrementally; do not interpret this list as completed functionality. Each phase requires API, UI, authorization, tests, migrations where needed, and matching documentation.

0. Audit baseline and reproduce deployment; establish reliable tests and migration baseline (in progress).
1. Secure bootstrap, session/auth hardening, permissions, tenant/project isolation, engagement and deny-by-default scope with connection-time controls, audit, design system.
2. Scoped recon, asset deduplication and provenance, DNS/TLS, graph, notifications, evidence and reports.
3. Vulnerability ingestion, evidence-based matching, risk, findings and remediation.
4. Read-only AD collectors, inventory, relationships and evidence-backed posture.
5. Assessment workflow, notes, evidence, retesting and lab mode.
6. Read-only cloud and scoped web/API assessments.
7. Threat intelligence and evidence-backed compliance mappings.
8. Deterministic correlation and bounded relationship/path analysis.
9. Optional permission-filtered evidence-grounded AI.
10. Enterprise security review, operations, accessibility, CI, scalability and deployment.

Acceptance gates: relevant tests pass, migrations upgrade existing and fresh databases without data loss, security boundaries are exercised, workflows work end-to-end, deployment and docs are verified. Scanning remains disabled until its explicit security gates pass.
