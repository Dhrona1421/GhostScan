# Implementation status

Updated 2026-12-11. No phase is complete. The baseline audit is a static assessment with targeted automated tests, not a production certification.

| Feature | Description | Backend | Frontend | Database | Testing | Documentation | Completion |
|---|---|---|---|---|---|---|---|
| Audit / planning | Inventory, boundaries, threat model | Static inspection | Static inspection | Static inspection | Baseline and safety tests | Initial documents | Partial; deployment and full workflows unverified |
| Scan safety gate | Deny new and previously queued outbound jobs | API 503, worker fails queued/running jobs | Unavailability notice; history retained | Existing job status only; no migration | API, worker and cancellation regression tests | Audit, threat model | Interim mitigation; scope engine missing |
| Authentication / bootstrap | Viewer registration; local one-time admin setup and audit | Partial; refresh tokens lack revocation and MFA | Registration explains viewer access | User table plus bootstrap marker; targeted migration | Bootstrap, role audit, migration and basic auth tests | Bootstrap guide | Partial; production security not complete |
| Organization administration | Scoped member revocation and platform-admin owner roles | Owners can remove ordinary members; platform admin directly adds users and changes roles | Organization page and safeguards | Existing organizations/members | API and PostgreSQL race checks | Organization administration guide | Partial; no tenant isolation |
| Organization invitations | One-use codes bound to account IDs | Owner/admin create or revoke; authenticated recipient accepts ordinary membership | Issue, revoke, accept; code shown once | Hashed token and lifecycle migration | SQLite API tests and PostgreSQL claim race | Invitation guide | Partial; no email delivery, identity verification or comprehensive rate limiting |
| Project organization mapping | Manual, one-time assignment; owner membership gate | Global admin maps; owner and membership required for mapped projects, admin access global | Project assignment form | Nullable indexed FK, no automatic backfill | SQLite migration and API access tests; synthetic PostgreSQL migration and assignment race | Assignment guide | Partial; not multi-tenant isolation |
| Project sharing / backfill | Reviewed explicit mappings and viewer/editor project membership | Local dry-run/resumable backfill; project members gated by organization membership | Project member management | Project members table; nullable project organization | SQLite membership/revocation/backfill tests | Membership/backfill guide | Partial; global admins remain unrestricted |
| RBAC/tenancy | Organization and project isolation | Limited organization-owner administration; global platform admins unrestricted | Partial | Nullable project organization | Some cross-user tests, no complete cross-tenant suite | Tenant plan | Missing; never use for mutually untrusted tenants |
| Migration baseline | Frozen initial schema and bootstrap revision | Fresh upgrade; legacy adoption requires manual review | N/A | Alembic baseline added | SQLite fresh/adoption and synthetic PostgreSQL 16.2 upgrade/restore | Migration guide | Partial; full schema equivalence and operational restore testing outstanding |
| Production configuration | Validate production secrets and endpoints | Startup guardrails; no automatic production schema creation | N/A | No change | Configuration unit tests only | Production configuration guide | Partial; TLS integration and deployment unverified |
| Scope engine | Approved targets and safe connections | Missing; scan disabled | Notice only | Missing | No SSRF/rebinding transport tests | Threat model | Missing |
| Projects/assets | Inventory and project management | Partial | Partial | Existing legacy models | Basic tests | Audit | Partial |
| Recon/reporting | Discovery and exports | Legacy code; outbound scanning disabled | Partial | Legacy | Not end-to-end verified | Audit | Partial |
| AD, vulnerability, cloud, assessments, evidence, remediation, correlation, AI | V2 modules | Missing | Missing | Missing | Missing | Roadmap only | Not started |

## Resume here

Next: expand resource-specific permissions and audit every project, child, report, worker, user and activity path; add cross-tenant tests before enforcing non-null organization ownership. Add verified identity, complete abuse controls and a scoped user-directory policy before using invitations in production. Organization reassignment remains unsupported. Test Redis/Celery TLS and keep scanning disabled until scoped networking is implemented.

Verification this increment: 56 backend SQLite tests passed; frontend production build passed. PostgreSQL 16.2 fresh and existing-schema migrations, isolated dump/restore and concurrent one-use invitation claim test passed. Complete tenant isolation, production restore/TLS, browser end-to-end, comprehensive throttling and worker authorization remain unverified.
