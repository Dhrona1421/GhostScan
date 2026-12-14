# Project membership and reviewed backfill

This is **not tenant isolation**. Global administrators retain platform-wide access and unassigned projects remain available to their owners. Bounded scoped DNS/TLS/HTTP worker code exists, but API submissions and worker execution remain disabled pending independent security review. Do not host mutually untrusted organizations.

## Sharing an assigned project

A global administrator can add or revoke project viewer/editor memberships on the project page or through `GET/POST /api/v1/projects/{id}/members` and `DELETE /api/v1/projects/{id}/members/{member_id}`. Assign the project to an organization first. The target must be an active, non-owner member of that organization. Editors must also have a global analyst/admin role. Owners are implicit and cannot be removed using this API. Actions are audited in the same transaction.

Readers and editors can read the project and its inventory, notes, graphs, reports and scan history. Editors with global analyst/admin permission can edit inventory and notes and cancel pre-existing jobs; new scan submissions and worker execution are disabled pending independent security review. Port discovery and vulnerability probing remain out of scope. Project settings, archive/delete and report generation remain owner/admin-only. Every non-admin must still belong to the project's organization; losing organization membership removes access even when a project membership remains. Global admins bypass this membership check. Organization owners may remove ordinary members within their organization; platform administrators manage role changes and project sharing. See `ORGANIZATION_ADMINISTRATION.md`.

## Local reviewed backfill

Back up and test restore, apply migrations, and stop conflicting administrative changes. Independently verify each mapping and owner. Create a local JSON manifest (1–500 entries), e.g.:

```json
[{"project_id": 12, "expected_owner_id": 34, "organization_id": 56}]
```

Only explicit numeric IDs are accepted; duplicate project IDs are rejected. The owner must already be an organization member. Run from a trusted backend environment, substituting real values:

```bash
python -m app.project_backfill --manifest reviewed.json --actor-id ADMIN_USER_ID
python -m app.project_backfill --manifest reviewed.json --actor-id ADMIN_USER_ID --apply --confirm-sha256 DIGEST_FROM_DRY_RUN
```

Dry-run prints the manifest digest and planned states without writes. The apply command verifies the exact file digest and preflights all mappings before making changes. Each assignment uses a conditional update, checks the expected owner again, and commits together with an audit event. Mappings already assigned to the same organization are skipped; conflicting assignments stop the operation. This makes resumption possible, **not** all-or-nothing: if a later item fails or the process stops, earlier commits remain. Re-run dry-run and review the resulting state before resuming. The actor ID is locally supplied audit attribution, not proof of operator identity; restrict host/database access and use an operational change record. No automatic organization reassignment or unassignment exists; same-organization project-owner transfer is a separate reviewed action. Never blindly alter database rows to repair mismatches.

## Historical cross-project links

New domain-parent references are checked against the project. Domain/host list responses, graph output and JSON reports suppress several foreign parent/domain/technology references from inconsistent historical records; the original data is not silently modified. These filters are not a substitute for database-level composite foreign keys or a complete integrity audit. Review and repair historical cross-project relationships before claiming isolation.
