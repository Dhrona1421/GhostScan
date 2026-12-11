"""Run interactively on a trusted host: python -m app.bootstrap."""
import getpass
import sys

from pydantic import ValidationError

from app.core.database import SessionLocal
from app.schemas.user import UserCreate
from app.services.bootstrap import BootstrapError, bootstrap_administrator


def main() -> int:
    if not sys.stdin.isatty():
        print("Setup requires an interactive terminal; passwords cannot be supplied as arguments or piped input.", file=sys.stderr)
        return 1
    try:
        email = input("Administrator email: ").strip()
        name = input("Administrator full name: ").strip()
        password = getpass.getpass("Administrator password: ")
        confirmation = getpass.getpass("Confirm password: ")
        if password != confirmation:
            print("Passwords do not match.", file=sys.stderr)
            return 1
        payload = UserCreate(email=email, full_name=name, password=password)
        with SessionLocal() as db:
            bootstrap_administrator(db, payload)
        print("Initial administrator created. Sign in with the chosen credentials.")
        return 0
    except (BootstrapError, ValidationError) as exc:
        # Pydantic validation errors can include the rejected password; do not print them.
        print(str(exc) if isinstance(exc, BootstrapError) else "Invalid input: check email, name and password length (8–128 characters, at most 72 UTF-8 bytes).", file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        print("\nSetup cancelled.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
