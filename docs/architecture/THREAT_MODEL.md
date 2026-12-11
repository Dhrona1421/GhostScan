# Threat model

Trust boundaries: anonymous browser/API, authenticated user, project ownership, API/database, broker/worker, untrusted network targets, report files and third-party libraries. No tenant isolation currently exists.

| Threat | Current control / gap | Required work |
|---|---|---|
| Public first-user takeover | Registration is viewer-only; local setup uses persistent marker and audit | Verify concurrent and PostgreSQL behavior; secure offline recovery |
| Malicious authenticated user / cross-tenant access | Owner/admin checks, global admin; no tenants | Tenant-scoped queries, permissions, adversarial tests |
| SSRF, redirects, rebinding, metadata | Scan API and updated workers fail closed; legacy transport unsafe | Scope and destination-pinned connection validation, redirect validation, network isolation, tests |
| Old running worker | No retroactive interruption | Stop/restart old workers before relying on gate |
| Stolen JWT / default secret | Known default secret, reusable refresh, localStorage | Mandatory secure configuration, rotation/revocation and session design |
| Malicious target/upload/integration | No evidence upload/collector yet; legacy target output untrusted | Bounded parsing, file validation, sandboxing and provider validation |
| Broker/job abuse | Worker gate; broker lacks auth by default | Isolate/authenticate broker, worker authorization and resource limits |
| Compromised collector or AI prompt injection | Modules absent | Authenticate/revoke collectors; permission-filter AI retrieval, treat content as untrusted |
| Supply chain | Direct pins only, no npm lock | Dependency/secret scanning, lockfiles, upgrades and reproducible builds |
| Audit tampering/data loss | Basic activity rows only | Transactional audit, access control, retention, backup/restore tests |

The application is not production-ready. This model is preliminary and must be reviewed as components are introduced.
