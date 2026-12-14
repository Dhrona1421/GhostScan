# Threat model

Trust boundaries: anonymous browser/API, authenticated user, project ownership, API/database, broker/worker, untrusted network targets, report files and third-party libraries. No tenant isolation currently exists.

| Threat | Current control / gap | Required work |
|---|---|---|
| Public first-user takeover | Registration is viewer-only; local setup uses persistent marker and audit | Verify concurrent and PostgreSQL behavior; secure offline recovery |
| Malicious authenticated user / cross-tenant access | Owner/admin checks, global admin; no tenants | Tenant-scoped queries, permissions, adversarial tests |
| SSRF, redirects, rebinding, metadata | The API checks project authorization/exact scope, audits supported in-scope attempts and returns 503 without creating a job or calling the broker. The worker repeats target/project/scope checks and rejects queued tasks before claim or transport construction while the shared gate is closed. The downstream implementation uses DNS-answer validation, pinned HTTP/TLS destinations, Host/SNI preservation, scoped redirects, bounded output/deadlines and cooperative cancellation. Synthetic transport tests cover policy paths; fake-transport worker lifecycle tests use a test-only gate override. Limits are process-local; authorization is an operator attestation; no egress firewall exists. | Keep the shared gate closed. Before any future enablement, complete independent authorization/security review, cluster-wide controls, egress isolation, controlled-service E2E, adversarial DNS-rebinding/SSRF tests and deployment verification |
| Old running worker | No retroactive interruption | Stop/restart old workers before relying on gate |
| Stolen JWT / default secret | Short-lived access JWTs, server-side rotating/revocable refresh sessions, HttpOnly cookie and refreshed secret configuration; no MFA or browser E2E | Verify production secret rotation/cookie policy, add MFA where required, and test complete browser/session threat paths |
| Malicious target/upload/integration | No evidence upload/collector yet; legacy target output untrusted | Bounded parsing, file validation, sandboxing and provider validation |
| Broker/job abuse | Worker gate; broker lacks auth by default | Isolate/authenticate broker, worker authorization and resource limits |
| Compromised collector or AI prompt injection | Modules absent | Authenticate/revoke collectors; permission-filter AI retrieval, treat content as untrusted |
| Supply chain | Pinned Python requirements and tracked npm lockfile; recent local audits clean | Repeat dependency/secret scanning in CI, automate reviewed updates, and verify image provenance/reproducible builds |
| Audit tampering/data loss | Basic activity rows only | Transactional audit, access control, retention, backup/restore tests |

The application is not production-ready. This model is preliminary and must be reviewed as components are introduced.
