# Data flow

Current: browser sends bearer token to API; dependencies load user and routes authorize against role and project ownership; routes persist project/inventory records to SQLAlchemy. Dashboard aggregates project-scoped records; reports read project data and write files. Worker jobs previously read queued targets and executed DNS/TLS/HTTP; they now fail closed and new submissions return 503. Existing workers must be restarted to enforce this change.

Future: authenticated authorized user creates an engagement with explicit scope → worker rechecks authorization and current scope → controlled transport validates and pins destination, revalidates redirects → observations persist with source/time → reviewed findings, evidence and reports reference these records. This future flow is not implemented.
