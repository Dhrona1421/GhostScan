"""Local reviewed project mapping: python -m app.project_backfill --help."""
import argparse
import sys
from pydantic import ValidationError
from app.core.database import SessionLocal
from app.models.user import User, UserRole
from app.services.project_backfill import apply, load_manifest, plan


def main() -> int:
    parser = argparse.ArgumentParser(description="Review or apply an explicit project organization mapping")
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--actor-id", required=True, type=int, help="Existing active global administrator recorded as actor")
    parser.add_argument("--apply", action="store_true", help="Apply each mapping; earlier successful items remain committed if interrupted")
    parser.add_argument("--confirm-sha256", help="Required with --apply; digest displayed by dry run")
    args = parser.parse_args()
    try:
        digest, mappings = load_manifest(args.manifest)
        print(f"Manifest SHA-256: {digest}")
        if args.apply and args.confirm_sha256 != digest:
            raise ValueError("Apply requires the exact reviewed manifest SHA-256")
        with SessionLocal() as db:
            actor = db.get(User, args.actor_id)
            if actor is None or not actor.is_active or actor.role != UserRole.ADMIN:
                raise ValueError("An active global administrator actor is required")
            if args.apply:
                for project_id, state in apply(db, mappings, actor):
                    print(f"project_id={project_id}: {state}")
            else:
                for mapping, state in plan(db, mappings):
                    print(f"project_id={mapping.project_id} owner_id={mapping.expected_owner_id} organization_id={mapping.organization_id}: {state}")
        return 0
    except (OSError, ValueError, ValidationError) as exc:
        # Do not print Pydantic input values or manifest content on parse errors.
        print("Backfill failed: " + ("Invalid manifest" if isinstance(exc, ValidationError) else str(exc)), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
