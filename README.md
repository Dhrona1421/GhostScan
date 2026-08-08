# GhostScan v1.0.0

The first public release of GhostScan — a passive reconnaissance and attack-surface intelligence platform for authorized security assessments.

## Highlights

* Full-stack Next.js + FastAPI architecture
* JWT authentication and role-based access control
* Authorized project and target management
* Background reconnaissance with Celery
* DNS, TLS and HTTP reconnaissance
* Technology fingerprinting
* Scan progress tracking
* Attack-surface visualization
* Security reports
* Audit logging
* PostgreSQL + Redis infrastructure
* Docker Compose deployment
* Automated backend tests

## Security

GhostScan is designed for authorized security assessments only.

It does not provide exploitation, credential attacks, or unauthorized access functionality.

## Known Limitations

* Subdomain enumeration is planned for a future release.
* Technology fingerprinting is intentionally lightweight.
* Additional SSRF hardening and security-focused tests are planned before production deployment.

## Roadmap

### v1.1

* Enhanced target validation
* Improved SSRF protections
* Expanded technology detection
* Better scan cancellation
* Additional security tests

### v1.2

* Advanced attack-surface graphing
* Expanded passive reconnaissance
* Improved reporting
* CI/CD security checks
