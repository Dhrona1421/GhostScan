"""
Passive / low-impact reconnaissance helpers.

Scope, intentionally: these functions only perform read-only, standard
protocol interactions that any client performs when visiting a site or
resolving a domain — DNS resolution, fetching public DNS records, TLS
certificate inspection via a normal handshake, and reading HTTP response
headers from a normal GET request. There is no port scanning of arbitrary
ranges, no credential guessing, no exploitation, and no traffic designed to
disrupt or gain unauthorized access to a system.

Callers (Celery tasks) are responsible for ensuring the target belongs to
a project whose owner has confirmed authorization (Project.authorization_confirmed).
"""
from __future__ import annotations

import socket
import ssl
from datetime import datetime, timezone
from typing import Any

import dns.resolver
import httpx


def resolve_dns_records(domain: str) -> dict[str, list[str]]:
    """Fetch standard public DNS record types for a domain."""
    records: dict[str, list[str]] = {}
    for rtype in ("A", "AAAA", "MX", "TXT", "NS", "CNAME"):
        try:
            answers = dns.resolver.resolve(domain, rtype, lifetime=5.0)
            records[rtype] = [str(r) for r in answers]
        except Exception:
            records[rtype] = []
    return records


def fetch_ssl_certificate(domain: str, port: int = 443) -> dict[str, Any] | None:
    """Perform a standard TLS handshake and read the presented certificate."""
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((domain, port), timeout=5) as sock:
            with ctx.wrap_socket(sock, server_hostname=domain) as ssock:
                cert = ssock.getpeercert()
        return {
            "subject": cert.get("subject"),
            "issuer": cert.get("issuer"),
            "notBefore": cert.get("notBefore"),
            "notAfter": cert.get("notAfter"),
            "subjectAltName": cert.get("subjectAltName"),
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }
    except Exception:
        return None


def fetch_http_headers(domain: str) -> dict[str, Any]:
    """Issue a normal HTTP(S) GET and record response headers + server banner."""
    result: dict[str, Any] = {"headers": {}, "status_code": None, "web_server": None}
    for scheme in ("https", "http"):
        try:
            with httpx.Client(timeout=6.0, follow_redirects=True) as client:
                resp = client.get(f"{scheme}://{domain}")
            result["headers"] = dict(resp.headers)
            result["status_code"] = resp.status_code
            result["web_server"] = resp.headers.get("server")
            return result
        except Exception:
            continue
    return result


def detect_technologies(headers: dict[str, Any]) -> list[dict[str, str]]:
    """
    Very lightweight technology fingerprinting from response headers.
    Real implementations would use a signature database (e.g. Wappalyzer
    rules); this is a small illustrative subset that's easy to extend.
    """
    techs: list[dict[str, str]] = []
    server = (headers.get("server") or "").lower()
    powered_by = (headers.get("x-powered-by") or "").lower()

    signatures = {
        "nginx": ("Nginx", "Web Server"),
        "apache": ("Apache", "Web Server"),
        "cloudflare": ("Cloudflare", "CDN/Security"),
        "express": ("Express.js", "Web Framework"),
        "php": ("PHP", "Language/Runtime"),
        "asp.net": ("ASP.NET", "Web Framework"),
        "wordpress": ("WordPress", "CMS"),
    }
    haystack = f"{server} {powered_by}"
    for needle, (name, category) in signatures.items():
        if needle in haystack:
            techs.append({"name": name, "category": category})
    return techs
