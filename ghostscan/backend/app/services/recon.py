"""Compatibility wrappers for scope-aware passive observations.

All outbound operations require a current project-scope validator and delegate
DNS, TLS and HTTP handling to :mod:`app.services.safe_transport`. There is no
fallback to unpinned sockets, environment proxies, or automatic redirects.
The worker currently calls ``ScopeAwareTransport`` directly so it can pass its
live cancellation and job-deadline checks through the full observation path.
"""
from __future__ import annotations

from typing import Any, Callable

from app.services.safe_transport import DNSObservation, ScopeAwareTransport, detect_technologies

ScopeValidator = Callable[[str], bool]


def resolve_dns_records(domain: str, *, scope_validator: ScopeValidator) -> dict[str, Any]:
    """Collect bounded public DNS evidence after current scope verification."""
    return ScopeAwareTransport(domain, scope_validator).resolve_dns_records().as_dict()


def fetch_ssl_certificate(domain: str, *, scope_validator: ScopeValidator) -> dict[str, Any] | None:
    """Inspect TLS on a pinned public IP with the original hostname as SNI."""
    result = ScopeAwareTransport(domain, scope_validator).inspect_tls()
    return result if "error" not in result else None


def fetch_http_headers(domain: str, *, scope_validator: ScopeValidator) -> dict[str, Any]:
    """Collect bounded HTTP metadata through the scope-aware pinned transport."""
    return ScopeAwareTransport(domain, scope_validator).fetch_http_metadata()


# ``detect_technologies`` is re-exported here for existing service callers.
# Every result carries evidence and confidence and is not a vulnerability finding.
__all__ = [
    "DNSObservation",
    "ScopeAwareTransport",
    "detect_technologies",
    "fetch_http_headers",
    "fetch_ssl_certificate",
    "resolve_dns_records",
]
