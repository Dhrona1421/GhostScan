# Threat model

Trust boundaries: anonymous browser/API, authenticated user, project ownership, API/database, broker/worker, untrusted network targets, report files and third-party libraries. No tenant isolation currently exists.

| Threat | Current control / gap | Required work |
|---|---|---|
| Public first-user takeover | Registration is viewer-only; local setup uses persistent marker and audit | Verify concurrent and PostgreSQL behavior; secure offline recovery |
| Malicious authenticated user / cross-tenant access | Owner/admin checks, global admin; no tenants | Tenant-scoped queries, permissions, adversarial tests |
| SSRF, redirects, rebinding, metadata | API checks exact active hostname scope and the worker fails closed before network helpers. A standalone transport validates A/AAAA answers, pins HTTP/TLS connections to checked addresses, preserves Host/SNI, rejects non-global destinations and revalidates scoped redirects; synthetic tests cover policy paths. It is not integrated into the worker, has only process-local limits, no egress firewall or independently verified authorization | Keep scans disabled. Complete authorization review, worker integration, cluster-wide controls, egress isolation, controlled-service E2E, adversarial DNS-rebinding/SSRF tests and independent security review before any network execution |
| Old running worker | No retroactive interruption | Stop/restart old workers before relying on gate |
| Stolen JWT / default secret | Short-lived access JWTs, server-side rotating/revocable refresh sessions, HttpOnly cookie and refreshed secret configuration; no MFA or browser E2E | Verify production secret rotation/cookie policy, add MFA where required, and test complete browser/session threat paths |
| Malicious target/upload/integration | No evidence upload/collector yet; legacy target output untrusted | Bounded parsing, file validation, sandboxing and provider validation |
| Broker/job abuse | Worker gate; broker lacks auth by default | Isolate/authenticate broker, worker authorization and resource limits |
| Compromised collector or AI prompt injection | Modules absent | Authenticate/revoke collectors; permission-filter AI retrieval, treat content as untrusted |
| Supply chain | Pinned Python requirements and tracked npm lockfile; recent local audits clean | Repeat dependency/secret scanning in CI, automate reviewed updates, and verify image provenance/reproducible builds |
| Audit tampering/data loss | Basic activity rows only | Transactional audit, access control, retention, backup/restore tests |

The application is not production-ready. This model is preliminary and must be reviewed as components are introduced.
