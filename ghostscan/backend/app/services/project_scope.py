"""Fail-closed, exact-host project scope primitives.

This module validates and looks up stored authorization scope only. The
pinned transport is integrated into the bounded worker implementation, but a
shared hard-closed gate blocks API submissions and worker execution pending
independent security review.
"""
from __future__ import annotations

import ipaddress
import re
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.project import Project, ProjectStatus
from app.models.project_scope import ProjectScope
from app.models.report import ActivityLog

_NUMERIC_ADDRESS_LABEL = re.compile(r"(?:0[xX][0-9a-fA-F]+|[0-9]+)\Z")
_HOST_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z")
_DISALLOWED_SUFFIXES = (
    ".localhost",
    ".local",
    ".internal",
    ".home.arpa",
    ".test",
    ".invalid",
    ".example",
)


class InvalidScopeHostname(ValueError):
    """Raised when an input is not one canonical public-DNS hostname."""


def canonicalize_hostname(value: str) -> str:
    """Return the canonical ASCII IDNA hostname; never accept URL/IP syntax.

    Scope is exact-match only. Wildcards, ports, URL components, IP literals,
    single-label names, numeric IPv4 shorthand, and local-use suffixes are
    rejected so they cannot be mistaken for a public DNS hostname.
    """
    if not isinstance(value, str) or not value or value != value.strip():
        raise InvalidScopeHostname("Enter a hostname without surrounding whitespace.")
    if any(char.isspace() for char in value):
        raise InvalidScopeHostname("Whitespace is not allowed in a hostname.")
    if any(char in value for char in ("*", "/", "\\", "?", "#", "@", ":", "[", "]", "%")):
        raise InvalidScopeHostname("Enter a hostname only; URLs, ports, IPs, and wildcards are not accepted.")

    candidate = value[:-1] if value.endswith(".") else value
    if not candidate or candidate.endswith("."):
        raise InvalidScopeHostname("The hostname is malformed.")

    try:
        ipaddress.ip_address(candidate)
    except ValueError:
        pass
    else:
        raise InvalidScopeHostname("IP address literals are not accepted as project scope.")

    try:
        hostname = candidate.encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise InvalidScopeHostname("The hostname is not valid IDNA DNS syntax.") from exc

    if len(hostname) > 253:
        raise InvalidScopeHostname("The hostname is too long.")
    labels = hostname.split(".")
    if len(labels) < 2 or any(not _HOST_LABEL.fullmatch(label) for label in labels):
        raise InvalidScopeHostname("Enter a fully qualified DNS hostname.")
    if len(labels) <= 4 and all(_NUMERIC_ADDRESS_LABEL.fullmatch(label) for label in labels):
        raise InvalidScopeHostname("Numeric IP-address shorthand is not accepted as project scope.")
    if labels[-1].isdigit():
        raise InvalidScopeHostname("A public DNS hostname must not end with a numeric label.")
    if hostname.endswith(_DISALLOWED_SUFFIXES):
        raise InvalidScopeHostname("Local-use and reserved test hostnames are not accepted as project scope.")
    return hostname


def _as_utc(value: datetime) -> datetime:
    # SQLite drops timezone information for DateTime(timezone=True); treat the
    # stored naive value as UTC, matching the API schema and server defaults.
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def get_active_scope_for_target(
    db: Session,
    project: Project,
    target: str,
    *,
    now: datetime | None = None,
) -> ProjectScope | None:
    """Return a live exact-host grant only for an active, attested project."""
    if not project.authorization_confirmed or project.status != ProjectStatus.ACTIVE:
        return None
    try:
        hostname = canonicalize_hostname(target)
    except InvalidScopeHostname:
        return None

    current_time = _as_utc(now or datetime.now(timezone.utc))
    scopes = (
        db.query(ProjectScope)
        .filter(
            ProjectScope.project_id == project.id,
            ProjectScope.hostname == hostname,
            ProjectScope.revoked_at.is_(None),
        )
        .order_by(ProjectScope.created_at.desc(), ProjectScope.id.desc())
        .limit(2)
        .all()
    )
    for scope in scopes:
        if _as_utc(scope.expires_at) > current_time:
            return scope
    return None


def revoke_project_scopes(
    db: Session,
    project_id: int,
    actor_id: int,
    reason: str,
    *,
    now: datetime | None = None,
) -> int:
    """Revoke all unrevoked grants and add audit events in the same transaction."""
    revoked_at = now or datetime.now(timezone.utc)
    scopes = (
        db.query(ProjectScope)
        .filter(ProjectScope.project_id == project_id, ProjectScope.revoked_at.is_(None))
        .all()
    )
    for scope in scopes:
        scope.revoked_at = revoked_at
        scope.revoked_by_id = actor_id
        scope.revocation_reason = reason[:512]
        db.add(scope)
        db.add(
            ActivityLog(
                user_id=actor_id,
                action="scope.revoke",
                detail=(
                    f"project_id={project_id}; scope_id={scope.id}; hostname={scope.hostname}; "
                    f"reason={reason[:256]}"
                ),
            )
        )
    return len(scopes)
