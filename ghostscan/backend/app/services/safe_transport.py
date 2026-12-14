"""Fail-closed outbound transport for explicitly scoped passive observations.

This module does not discover targets from arbitrary input. Callers must supply
an active-scope validator (normally backed by current worker database state).
Each DNS answer is checked before use, and HTTP connections are pinned to those
validated IP literals while retaining the hostname for the Host header, SNI,
and certificate verification. Environment proxy settings are never used.

The transport is limited to bounded DNS, TLS and HTTP metadata observations;
it does not perform port discovery, vulnerability probes, or exploitation. The
worker integration does not replace independent review, egress isolation, or
cluster-wide operational controls.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
import itertools
import ipaddress
import re
import ssl
import threading
import time
from typing import Any, Callable
from urllib.parse import urljoin, urlsplit, urlunsplit

import dns.resolver
import httpcore
import httpx
from cryptography import x509
from cryptography.hazmat.primitives import hashes

from app.services.project_scope import InvalidScopeHostname, canonicalize_hostname


DNS_QUERY_TIMEOUT_SECONDS = 1.5
DNS_OBSERVATION_TIMEOUT_SECONDS = 10.0
HTTP_OBSERVATION_TIMEOUT_SECONDS = 20.0
TLS_OBSERVATION_TIMEOUT_SECONDS = 12.0
MAX_DNS_ADDRESSES = 16
MAX_DNS_RECORDS_PER_TYPE = 64
MAX_DNS_RECORD_LENGTH = 1024
MAX_HTTP_RESPONSE_BYTES = 64 * 1024
MAX_HTTP_HEADER_VALUE_LENGTH = 1024
MAX_HTTP_REDIRECTS = 3
MAX_HTTP_REDIRECT_LOCATION_LENGTH = 2048
MAX_TLS_CHAIN_CERTIFICATES = 10
MAX_TLS_SAN_ENTRIES = 200
CONNECT_TIMEOUT_SECONDS = 3.0
READ_TIMEOUT_SECONDS = 2.0
MAX_CONCURRENT_OBSERVATIONS_PER_PROCESS = 2
MIN_SECONDS_BETWEEN_HTTP_REQUESTS_PER_HOST = 1.0
MAX_RATE_LIMIT_QUEUE_SECONDS = 3.0
MAX_RATE_LIMIT_TRACKED_HOSTS = 2048
ALLOWED_HTTP_PORTS = {80, 443}
REDIRECT_STATUSES = {300, 301, 302, 303, 307, 308}
DNS_RECORD_TYPES = ("A", "AAAA", "CNAME", "MX", "NS", "TXT", "SOA")
SECURITY_HEADER_NAMES = (
    "strict-transport-security",
    "content-security-policy",
    "x-content-type-options",
    "x-frame-options",
    "referrer-policy",
    "permissions-policy",
)
# The stdlib's ``is_global`` classification varies with Python releases and
# may treat protocol-assignment ranges as globally reachable. Conservatively
# block these special-use ranges in addition to the standard private/reserved
# checks below; false negatives are safer than special-network connections.
_DISALLOWED_SPECIAL_NETWORKS = tuple(
    ipaddress.ip_network(network)
    for network in (
        "192.0.0.0/24",
        "192.88.99.0/24",
        "2001::/23",
    )
)
_PUBLIC_RESPONSE_HEADERS = {
    "server",
    "x-powered-by",
    "content-type",
    "x-generator",
    "x-aspnet-version",
    "x-aspnetmvc-version",
    "strict-transport-security",
    "content-security-policy",
    "x-content-type-options",
    "x-frame-options",
    "referrer-policy",
    "permissions-policy",
}
ScopeValidator = Callable[[str], bool]
OperationCheck = Callable[[], None]
_OUTBOUND_SLOTS = threading.BoundedSemaphore(MAX_CONCURRENT_OBSERVATIONS_PER_PROCESS)


def _bounded_deadline(max_seconds: float, parent_deadline: float | None = None) -> float:
    """Return a monotonic deadline capped by both operation and job budgets."""
    local_deadline = time.monotonic() + max_seconds
    return min(local_deadline, parent_deadline) if parent_deadline is not None else local_deadline


_RATE_LOCK = threading.Lock()
_RATE_LOCK_BUCKETS = tuple(threading.Lock() for _ in range(256))
_NEXT_REQUEST_BY_HOST: dict[str, float] = {}


@contextmanager
def _outbound_slot(deadline: float | None = None):
    """Bound concurrent outbound observations in this worker process."""
    wait_timeout = CONNECT_TIMEOUT_SECONDS
    if deadline is not None:
        wait_timeout = min(wait_timeout, max(0.0, deadline - time.monotonic()))
    if wait_timeout <= 0 or not _OUTBOUND_SLOTS.acquire(timeout=wait_timeout):
        raise OutboundDenied("Outbound observation concurrency limit reached.")
    try:
        yield
    finally:
        _OUTBOUND_SLOTS.release()


def _wait_for_host_rate_limit(hostname: str, deadline: float | None = None) -> None:
    """Apply a conservative process-local interval between HTTP requests."""
    now = time.monotonic()
    with _RATE_LOCK:
        if hostname not in _NEXT_REQUEST_BY_HOST and len(_NEXT_REQUEST_BY_HOST) >= MAX_RATE_LIMIT_TRACKED_HOSTS:
            expired = [host for host, next_time in _NEXT_REQUEST_BY_HOST.items() if next_time < now]
            for host in expired:
                _NEXT_REQUEST_BY_HOST.pop(host, None)
            if len(_NEXT_REQUEST_BY_HOST) >= MAX_RATE_LIMIT_TRACKED_HOSTS:
                raise OutboundDenied("Process-local outbound rate tracker is full.")
        next_allowed = _NEXT_REQUEST_BY_HOST.get(hostname, now)
        delay = max(0.0, next_allowed - now)
        if delay > MAX_RATE_LIMIT_QUEUE_SECONDS:
            raise OutboundDenied("Per-host outbound request rate limit queue is full.")
        if deadline is not None and delay >= deadline - now:
            raise OutboundDenied("Outbound observation deadline expired in the rate-limit queue.")
        _NEXT_REQUEST_BY_HOST[hostname] = max(next_allowed, now) + MIN_SECONDS_BETWEEN_HTTP_REQUESTS_PER_HOST
    if delay:
        time.sleep(delay)
    if deadline is not None and time.monotonic() >= deadline:
        raise OutboundDenied("Outbound observation deadline expired before request.")


@contextmanager
def _outbound_request(
    hostname: str,
    deadline: float | None = None,
    *,
    check_callback: OperationCheck | None = None,
):
    """Serialize per-host starts and apply spacing in an observation slot."""
    # A fixed lock-bucket table avoids unbounded per-host lock allocation. Hash
    # collisions only make unrelated hosts more conservative; they do not relax
    # a hostname's interval. Holding the bucket until I/O finishes also prevents
    # scheduler delays from allowing two queued same-host requests to start at once.
    lock = _RATE_LOCK_BUCKETS[hash(hostname) % len(_RATE_LOCK_BUCKETS)]
    wait_timeout = MAX_RATE_LIMIT_QUEUE_SECONDS
    if deadline is not None:
        wait_timeout = min(wait_timeout, max(0.0, deadline - time.monotonic()))
    if wait_timeout <= 0 or not lock.acquire(timeout=wait_timeout):
        raise OutboundDenied("Per-host outbound request rate limit queue is full.")
    try:
        _wait_for_host_rate_limit(hostname, deadline)
        if check_callback is not None:
            check_callback()
        yield
    finally:
        lock.release()


class OutboundDenied(RuntimeError):
    """A scope, DNS, or destination policy rejected an outbound operation."""


class DNSResolutionError(OutboundDenied):
    """A hostname did not resolve completely to permitted public addresses."""


@dataclass(frozen=True)
class DNSObservation:
    hostname: str
    addresses: tuple[str, ...]
    records: dict[str, list[str]]
    query_errors: dict[str, str]
    ttls: dict[str, int]
    observed_at: str

    def as_dict(self) -> dict[str, Any]:
        """JSON-safe, bounded DNS evidence for persistence and reports."""
        result: dict[str, Any] = {kind: list(values) for kind, values in self.records.items()}
        result["_meta"] = {
            "resolved_addresses": list(self.addresses),
            "query_errors": dict(self.query_errors),
            "ttls_seconds": dict(self.ttls),
            "observed_at": self.observed_at,
        }
        return result


def validate_public_address(value: str | ipaddress.IPv4Address | ipaddress.IPv6Address) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    """Parse and require one globally routable unicast IP address.

    IPv4-mapped IPv6, scoped IPv6 literals, and selected protocol-assignment
    ranges are rejected to avoid alternate representations, special-purpose
    destinations, and interface-zone routing ambiguity.
    """
    if isinstance(value, (ipaddress.IPv4Address, ipaddress.IPv6Address)):
        address = value
        rendered = str(value)
    else:
        if not isinstance(value, str) or not value or "%" in value:
            raise OutboundDenied("Destination is not a valid unscoped IP address.")
        rendered = value
        try:
            address = ipaddress.ip_address(value)
        except ValueError as exc:
            raise OutboundDenied("Destination is not a valid IP address.") from exc

    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        raise OutboundDenied("IPv4-mapped IPv6 destinations are not permitted.")
    if (
        not address.is_global
        or address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_multicast
        or address.is_reserved
        or address.is_unspecified
        or any(address in network for network in _DISALLOWED_SPECIAL_NETWORKS)
    ):
        raise OutboundDenied("Destination is not a globally routable unicast address.")
    # Use this local to guard against unusual string/IP subclass behavior.
    if str(address) != str(ipaddress.ip_address(rendered)):
        raise OutboundDenied("Destination IP did not pass canonical validation.")
    return address


def _query_dns(
    resolver: Any,
    hostname: str,
    record_type: str,
    deadline: float | None = None,
) -> tuple[list[str], int | None, str | None]:
    lifetime = DNS_QUERY_TIMEOUT_SECONDS
    if deadline is not None:
        lifetime = min(lifetime, deadline - time.monotonic())
        if lifetime <= 0:
            return [], None, "DeadlineExceeded"
    try:
        answer = resolver.resolve(
            hostname,
            record_type,
            lifetime=lifetime,
            search=False,
            raise_on_no_answer=False,
        )
        rrset = getattr(answer, "rrset", None)
        if rrset is None:
            return [], None, None
        ttl = getattr(rrset, "ttl", None)
        record_count = len(rrset)
        if record_type in {"A", "AAAA"} and record_count > MAX_DNS_RECORDS_PER_TYPE:
            # A truncated IP answer set is not safe to connect to: an omitted
            # address could be private even when all retained values are public.
            return [], int(ttl) if ttl is not None else None, "TooManyAddressRecords"
        records = list(itertools.islice(rrset, MAX_DNS_RECORDS_PER_TYPE))
        values = [str(record)[:MAX_DNS_RECORD_LENGTH] for record in records]
        truncated = record_count > MAX_DNS_RECORDS_PER_TYPE
        return values, int(ttl) if ttl is not None else None, "RecordSetTruncated" if truncated else None
    except dns.resolver.NoAnswer:
        return [], None, None
    except dns.resolver.NXDOMAIN:
        return [], None, "NXDOMAIN"
    except Exception as exc:  # DNS errors are data; never downgrade address validation.
        return [], None, type(exc).__name__[:64]


def resolve_public_target(
    hostname: str,
    resolver: Any | None = None,
    *,
    deadline: float | None = None,
    check_callback: OperationCheck | None = None,
) -> DNSObservation:
    """Resolve supported DNS records and reject partial or unsafe A/AAAA data.

    All A and AAAA answers are validated, not only the address ultimately used
    for a connection. If either address-family query fails unexpectedly, the
    resolver result is considered incomplete and no connection is permitted.
    """
    try:
        canonical = canonicalize_hostname(hostname)
    except InvalidScopeHostname as exc:
        raise OutboundDenied("Target must be a canonical fully qualified DNS hostname.") from exc

    resolver = resolver or dns.resolver.Resolver()
    if deadline is None:
        deadline = time.monotonic() + DNS_OBSERVATION_TIMEOUT_SECONDS
    records: dict[str, list[str]] = {}
    query_errors: dict[str, str] = {}
    ttls: dict[str, int] = {}
    validated_addresses: set[ipaddress.IPv4Address | ipaddress.IPv6Address] = set()

    for record_type in DNS_RECORD_TYPES:
        if check_callback is not None:
            check_callback()
        values, ttl, error = _query_dns(resolver, canonical, record_type, deadline)
        if check_callback is not None:
            check_callback()
        records[record_type] = values
        if ttl is not None:
            ttls[record_type] = ttl
        if error:
            query_errors[record_type] = error

        if record_type not in {"A", "AAAA"}:
            continue
        if error and error != "NXDOMAIN":
            raise DNSResolutionError(f"The {record_type} DNS answer is incomplete; refusing outbound traffic.")
        for value in values:
            try:
                address = validate_public_address(value)
            except OutboundDenied as exc:
                raise DNSResolutionError("At least one DNS answer is not a permitted public destination.") from exc
            if (record_type == "A" and address.version != 4) or (record_type == "AAAA" and address.version != 6):
                raise DNSResolutionError("DNS answer family does not match its record type.")
            validated_addresses.add(address)

        if len(validated_addresses) > MAX_DNS_ADDRESSES:
            raise DNSResolutionError("Hostname has too many DNS destinations for a bounded observation.")

    if any(query_errors.get(kind) not in (None, "NXDOMAIN") for kind in ("A", "AAAA")):
        raise DNSResolutionError("DNS address-family lookup did not complete safely.")
    if validated_addresses and any(query_errors.get(kind) == "NXDOMAIN" for kind in ("A", "AAAA")):
        raise DNSResolutionError("DNS address-family answers were inconsistent.")
    if not validated_addresses:
        raise DNSResolutionError("Hostname did not resolve to a public IP address.")

    ordered = tuple(str(address) for address in sorted(validated_addresses, key=lambda item: (item.version, int(item))))
    return DNSObservation(
        hostname=canonical,
        addresses=ordered,
        records=records,
        query_errors=query_errors,
        ttls=ttls,
        observed_at=datetime.now(timezone.utc).isoformat(),
    )


class _CapturedNetworkStream:
    """Delegating stream with an absolute wall-clock deadline."""

    def __init__(self, stream: Any, backend: "_PinnedNetworkBackend") -> None:
        self._stream = stream
        self._backend = backend

    def __getattr__(self, name: str) -> Any:
        return getattr(self._stream, name)

    def _remaining(self, timeout: float | None, *, connecting: bool = False) -> float | None:
        if self._backend.deadline is None:
            return timeout
        remaining = self._backend.deadline - time.monotonic()
        if remaining <= 0:
            error = httpcore.ConnectTimeout if connecting else httpcore.ReadTimeout
            raise error("Outbound observation deadline exceeded.")
        return remaining if timeout is None else min(timeout, remaining)

    def _assert_current_scope(self, message: str) -> None:
        if not self._backend.scope_validator(self._backend.hostname):
            raise OutboundDenied(message)

    def read(self, max_bytes: int, timeout: float | None = None) -> bytes:
        self._assert_current_scope("Project authorization scope expired during the response.")
        return self._stream.read(max_bytes, timeout=self._remaining(timeout))

    def write(self, buffer: bytes, timeout: float | None = None) -> None:
        self._assert_current_scope("Project authorization scope expired before a network write.")
        return self._stream.write(buffer, timeout=self._remaining(timeout))

    def start_tls(self, *args: Any, **kwargs: Any) -> Any:
        self._assert_current_scope("Project authorization scope expired before TLS negotiation.")
        kwargs["timeout"] = self._remaining(kwargs.get("timeout"), connecting=True)
        tls_stream = self._stream.start_tls(*args, **kwargs)
        try:
            self._assert_current_scope("Project authorization scope expired before the HTTP request.")
        except Exception:
            tls_stream.close()
            raise
        self._backend.last_tls_stream = tls_stream
        return _CapturedNetworkStream(tls_stream, self._backend)


class _PinnedNetworkBackend(httpcore.SyncBackend):
    """httpcore backend that can connect only to prevalidated IP literals."""

    def __init__(
        self,
        hostname: str,
        addresses: tuple[str, ...],
        scope_validator: ScopeValidator,
        base_backend: Any | None = None,
        deadline: float | None = None,
    ) -> None:
        super().__init__()
        self.hostname = canonicalize_hostname(hostname)
        self.addresses = tuple(str(validate_public_address(value)) for value in addresses)
        if not self.addresses or len(self.addresses) > MAX_DNS_ADDRESSES:
            raise OutboundDenied("No bounded public destination set is available.")
        self.scope_validator = scope_validator
        self.base_backend = base_backend or httpcore.SyncBackend()
        self.deadline = deadline
        self.last_tls_stream: Any | None = None
        self.last_peer_ip: str | None = None

    def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Any = None,
    ) -> Any:
        try:
            requested_host = canonicalize_hostname(host)
        except InvalidScopeHostname as exc:
            raise OutboundDenied("Transport refused a non-hostname origin.") from exc
        if requested_host != self.hostname:
            raise OutboundDenied("Transport origin does not match the authorized hostname.")
        if port not in ALLOWED_HTTP_PORTS:
            raise OutboundDenied("Only standard HTTP and HTTPS ports are permitted.")
        if not self.scope_validator(requested_host):
            raise OutboundDenied("The hostname no longer has active project authorization scope.")

        total_timeout = min(timeout or CONNECT_TIMEOUT_SECONDS, CONNECT_TIMEOUT_SECONDS)
        connect_deadline = time.monotonic() + max(total_timeout, 0.05)
        if self.deadline is not None:
            connect_deadline = min(connect_deadline, self.deadline)
        last_error: Exception | None = None
        for address in self.addresses:
            remaining = connect_deadline - time.monotonic()
            if remaining <= 0:
                break
            # Recheck each address at the connection boundary. DNS is never
            # consulted here; only an already-validated literal is connected.
            parsed_address = validate_public_address(address)
            if not self.scope_validator(requested_host):
                raise OutboundDenied("Project authorization scope expired before connection.")
            try:
                stream = self.base_backend.connect_tcp(
                    str(parsed_address),
                    port,
                    timeout=remaining,
                    local_address=local_address,
                    socket_options=socket_options,
                )
                self.last_peer_ip = str(parsed_address)
                self.last_tls_stream = None
                return _CapturedNetworkStream(stream, self)
            except (httpcore.ConnectError, httpcore.ConnectTimeout) as exc:
                last_error = exc
        if last_error is not None:
            raise last_error
        raise httpcore.ConnectTimeout("No permitted destination connected before the timeout.")

    def connect_unix_socket(self, *args: Any, **kwargs: Any) -> Any:
        raise OutboundDenied("Unix-domain socket destinations are not permitted.")


def _ssl_context(*, verify: bool) -> ssl.SSLContext:
    if verify:
        context = ssl.create_default_context()
    else:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return context


def _chain_certificate_metadata(ssl_object: Any) -> tuple[list[dict[str, str]], str]:
    chain_getter = getattr(ssl_object, "get_unverified_chain", None)
    raw_chain: list[Any] = []
    if callable(chain_getter):
        try:
            raw_chain = list(itertools.islice(chain_getter(), MAX_TLS_CHAIN_CERTIFICATES))
        except Exception:
            raw_chain = []

    chain: list[dict[str, str]] = []
    for raw_certificate in raw_chain:
        try:
            pem = raw_certificate.public_bytes()
            if isinstance(pem, str):
                pem = pem.encode("ascii")
            certificate = x509.load_pem_x509_certificate(pem)
            chain.append({
                "subject": certificate.subject.rfc4514_string()[:512],
                "issuer": certificate.issuer.rfc4514_string()[:512],
                "sha256_fingerprint": certificate.fingerprint(hashes.SHA256()).hex(),
                "not_before": _certificate_time(certificate, "not_valid_before"),
                "not_after": _certificate_time(certificate, "not_valid_after"),
            })
        except Exception:
            continue
    return chain, "peer_chain" if chain else "leaf_only_or_unavailable"


def _certificate_time(certificate: x509.Certificate, field: str) -> str:
    utc_field = f"{field}_utc"
    value = getattr(certificate, utc_field, None)
    if value is None:
        value = getattr(certificate, field).replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def _certificate_metadata(ssl_object: Any, *, validated: bool, peer_ip: str | None) -> dict[str, Any] | None:
    try:
        der_certificate = ssl_object.getpeercert(binary_form=True)
        if not der_certificate:
            return None
        certificate = x509.load_der_x509_certificate(der_certificate)
        chain, chain_source = _chain_certificate_metadata(ssl_object)
        if not chain:
            chain = [{
                "subject": certificate.subject.rfc4514_string()[:512],
                "issuer": certificate.issuer.rfc4514_string()[:512],
                "sha256_fingerprint": certificate.fingerprint(hashes.SHA256()).hex(),
                "not_before": _certificate_time(certificate, "not_valid_before"),
                "not_after": _certificate_time(certificate, "not_valid_after"),
            }]
        try:
            alternative_names = certificate.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
            sans = []
            for name in itertools.islice(alternative_names, MAX_TLS_SAN_ENTRIES):
                if isinstance(name, x509.DNSName):
                    sans.append(name.value[:253])
                elif isinstance(name, x509.IPAddress):
                    sans.append(str(name.value)[:64])
        except x509.ExtensionNotFound:
            sans = []
        return {
            "hostname": None,
            "peer_ip": peer_ip,
            "tls_version": ssl_object.version(),
            "certificate_validated": validated,
            "subject": certificate.subject.rfc4514_string()[:512],
            "issuer": certificate.issuer.rfc4514_string()[:512],
            "subject_alt_names": sans,
            "not_before": _certificate_time(certificate, "not_valid_before"),
            "not_after": _certificate_time(certificate, "not_valid_after"),
            "sha256_fingerprint": certificate.fingerprint(hashes.SHA256()).hex(),
            "certificate_chain": chain,
            "certificate_chain_source": chain_source,
            "observed_at": datetime.now(timezone.utc).isoformat(),
        }
    except Exception:
        return None


class _MetadataHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._in_title = False
        self._title_parts: list[str] = []
        self.generator: str | None = None
        self.script_paths: list[str] = []
        self.markers: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_map = {name.lower(): value or "" for name, value in attrs}
        tag = tag.lower()
        if tag == "title":
            self._in_title = True
        if tag == "meta" and attrs_map.get("name", "").strip().lower() == "generator":
            value = attrs_map.get("content", "").strip()
            if value:
                self.generator = value[:160]
        if tag == "script" and attrs_map.get("src") and len(self.script_paths) < 20:
            source = attrs_map["src"][:512]
            try:
                self.script_paths.append(urlsplit(source).path[:256].lower())
            except ValueError:
                pass
        if attrs_map.get("id", "").lower() == "__next":
            self.markers.add("id=__next")
        for marker in ("data-reactroot", "data-v-app", "ng-version"):
            if marker in attrs_map:
                self.markers.add(marker)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title and sum(map(len, self._title_parts)) < 512:
            self._title_parts.append(data[:512])

    @property
    def title(self) -> str | None:
        value = " ".join("".join(self._title_parts).split())[:512]
        return value or None


def _html_signals(body: bytes, content_type: str | None) -> dict[str, Any]:
    if not content_type or not any(kind in content_type.lower() for kind in ("text/html", "application/xhtml+xml")):
        return {"page_title": None, "generator": None, "script_paths": [], "markers": []}
    charset_match = re.search(r"charset\s*=\s*[\"']?([a-zA-Z0-9._-]{1,40})", content_type, re.IGNORECASE)
    charset = charset_match.group(1) if charset_match else "utf-8"
    try:
        text = body.decode(charset, errors="replace")
    except (LookupError, UnicodeError):
        text = body.decode("utf-8", errors="replace")
    parser = _MetadataHTMLParser()
    try:
        parser.feed(text)
    except Exception:
        pass
    return {
        "page_title": parser.title,
        "generator": parser.generator,
        "script_paths": parser.script_paths,
        "markers": sorted(parser.markers),
    }


def detect_technologies(
    headers: dict[str, str],
    html_signals: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Return evidence-backed indicators, not vulnerability claims."""
    html_signals = html_signals or {}
    results: dict[str, dict[str, Any]] = {}

    def add(name: str, category: str, evidence: dict[str, str], confidence: str, score: float, version: str | None = None) -> None:
        current = results.get(name)
        if current is None:
            current = {
                "name": name,
                "category": category,
                "version": version,
                "confidence": confidence,
                "confidence_score": score,
                "evidence": [],
            }
            results[name] = current
        elif current["version"] is None and version:
            current["version"] = version
        if evidence not in current["evidence"]:
            current["evidence"].append(evidence)

    server = (headers.get("server") or "").strip()[:256]
    powered_by = (headers.get("x-powered-by") or "").strip()[:256]
    header_signatures = (
        ("nginx", re.compile(r"\bnginx(?:/([0-9][A-Za-z0-9._+-]{0,30}))?", re.I), "Nginx", "Web server"),
        ("apache", re.compile(r"\bapache(?:/([0-9][A-Za-z0-9._+-]{0,30}))?", re.I), "Apache HTTP Server", "Web server"),
        ("cloudflare", re.compile(r"\bcloudflare\b", re.I), "Cloudflare", "CDN / edge"),
    )
    for key, pattern, name, category in header_signatures:
        value = server
        match = pattern.search(value)
        if match:
            version = match.group(1) if match.lastindex else None
            add(name, category, {"source": "http_header", "name": "server", "value": value[:160]}, "medium", 0.70, version)

    powered_signatures = (
        (re.compile(r"\bexpress(?:/([0-9][A-Za-z0-9._+-]{0,30}))?", re.I), "Express.js", "Web framework"),
        (re.compile(r"\bphp(?:/([0-9][A-Za-z0-9._+-]{0,30}))?", re.I), "PHP", "Language / runtime"),
        (re.compile(r"\basp\.net(?:/([0-9][A-Za-z0-9._+-]{0,30}))?", re.I), "ASP.NET", "Web framework"),
    )
    for pattern, name, category in powered_signatures:
        match = pattern.search(powered_by)
        if match:
            version = match.group(1) if match.lastindex else None
            add(name, category, {"source": "http_header", "name": "x-powered-by", "value": powered_by[:160]}, "medium", 0.70, version)

    generator = (html_signals.get("generator") or "")[:160]
    for needle, name, category in (
        ("wordpress", "WordPress", "CMS"),
        ("drupal", "Drupal", "CMS"),
        ("joomla", "Joomla", "CMS"),
    ):
        if needle in generator.lower():
            match = re.search(r"(?:^|\s)([0-9]+(?:\.[0-9A-Za-z+-]+){1,3})\b", generator)
            add(name, category, {"source": "html_meta_generator", "name": "generator", "value": generator}, "medium", 0.72, match.group(1) if match else None)

    script_paths = [str(value).lower()[:256] for value in html_signals.get("script_paths", [])[:20]]
    markers = {str(value).lower()[:64] for value in html_signals.get("markers", [])[:20]}
    if any("/_next/" in path for path in script_paths) or "id=__next" in markers:
        add("Next.js", "Web framework", {"source": "html_script_path", "name": "script", "value": "/_next/"}, "low", 0.48)
    if any("/wp-content/" in path for path in script_paths):
        add("WordPress", "CMS", {"source": "html_script_path", "name": "script", "value": "/wp-content/"}, "low", 0.45)
    if any("/sites/default/" in path for path in script_paths):
        add("Drupal", "CMS", {"source": "html_script_path", "name": "script", "value": "/sites/default/"}, "low", 0.45)

    return sorted(results.values(), key=lambda item: item["name"].lower())


class _HttpCoreResponseStream(httpx.SyncByteStream):
    def __init__(self, stream: Any) -> None:
        self._stream = stream

    def __iter__(self):
        yield from self._stream

    def close(self) -> None:
        close = getattr(self._stream, "close", None)
        if callable(close):
            close()


class _PinnedHTTPTransport(httpx.BaseTransport):
    def __init__(
        self,
        hostname: str,
        addresses: tuple[str, ...],
        scope_validator: ScopeValidator,
        *,
        ssl_context: ssl.SSLContext,
        base_backend: Any | None = None,
        deadline: float | None = None,
    ) -> None:
        self.hostname = canonicalize_hostname(hostname)
        self.backend = _PinnedNetworkBackend(hostname, addresses, scope_validator, base_backend, deadline)
        self._pool = httpcore.ConnectionPool(
            ssl_context=ssl_context,
            max_connections=1,
            max_keepalive_connections=0,
            keepalive_expiry=0,
            http1=True,
            http2=False,
            retries=0,
            network_backend=self.backend,
        )

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        raw_host = request.url.raw_host.decode("ascii").lower()
        if raw_host != self.hostname or request.method != "GET":
            raise OutboundDenied("Transport permits only GET requests to the explicitly scoped hostname.")
        explicit_port = request.url.port
        expected_port = 443 if request.url.scheme == "https" else 80 if request.url.scheme == "http" else None
        port = expected_port if explicit_port is None else explicit_port
        if expected_port is None or port != expected_port:
            raise OutboundDenied("Transport refused a non-standard HTTP origin or port.")
        core_request = httpcore.Request(
            method=request.method,
            url=httpcore.URL(
                scheme=request.url.raw_scheme,
                host=request.url.raw_host,
                port=port,
                target=request.url.raw_path,
            ),
            headers=request.headers.raw,
            content=request.stream,
            extensions=request.extensions,
        )
        try:
            response = self._pool.handle_request(core_request)
        except OutboundDenied:
            raise
        except Exception as exc:
            raise httpx.TransportError("Pinned outbound request failed.") from exc
        return httpx.Response(
            status_code=response.status,
            headers=response.headers,
            stream=_HttpCoreResponseStream(response.stream),
            extensions=response.extensions,
        )

    def close(self) -> None:
        self._pool.close()


def _permitted_url(url: str) -> tuple[str, str, int, str]:
    try:
        parsed = urlsplit(url)
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
            raise ValueError("unsupported scheme")
        if parsed.username is not None or parsed.password is not None:
            raise ValueError("credentials are not permitted")
        scheme = parsed.scheme.lower()
        port = parsed.port
        expected_port = 443 if scheme == "https" else 80
        if port is not None and port != expected_port:
            raise ValueError("non-standard port")
        hostname = canonicalize_hostname(parsed.hostname)
        path = parsed.path or "/"
        if len(path) > 1024 or len(parsed.query) > 1024 or any(ord(char) < 0x20 for char in path + parsed.query):
            raise ValueError("overlong or malformed request target")
        if "\\" in path or "\\" in parsed.query:
            raise ValueError("backslash request target")
        return scheme, hostname, expected_port, urlunsplit((scheme, hostname, path, parsed.query, ""))
    except (ValueError, InvalidScopeHostname) as exc:
        raise OutboundDenied("HTTP URL is not an allowed public web origin.") from exc


def _bounded_body(
    response: httpx.Response,
    limit: int = MAX_HTTP_RESPONSE_BYTES,
    *,
    check_callback: OperationCheck | None = None,
) -> tuple[bytes, bool]:
    body = bytearray()
    truncated = False
    try:
        for chunk in response.iter_raw(chunk_size=8192):
            if check_callback is not None:
                check_callback()
            if not chunk:
                continue
            remaining = limit - len(body)
            if remaining <= 0:
                truncated = True
                break
            body.extend(chunk[:remaining])
            if len(chunk) > remaining or len(body) >= limit:
                truncated = True
                break
    except httpx.HTTPError:
        # Headers and status still constitute useful evidence; body extraction
        # remains explicitly partial rather than converting the scan to success.
        truncated = True
    return bytes(body), truncated


def _safe_headers(headers: httpx.Headers) -> dict[str, str]:
    result: dict[str, str] = {}
    for name in _PUBLIC_RESPONSE_HEADERS:
        value = headers.get(name)
        if value is None:
            continue
        safe_value = "".join(char for char in value if char >= " " or char == "\t")
        result[name] = safe_value[:MAX_HTTP_HEADER_VALUE_LENGTH]
    return result


def _redirect_decision(
    current_url: str,
    location: str | None,
    scope_validator: ScopeValidator,
) -> tuple[str | None, dict[str, Any]]:
    if not location:
        return None, {"followed": False, "decision": "missing_location"}
    if len(location) > MAX_HTTP_REDIRECT_LOCATION_LENGTH or any(char.isspace() or ord(char) < 0x20 for char in location):
        return None, {"followed": False, "decision": "malformed_location"}
    try:
        destination = urljoin(current_url, location)
        scheme, hostname, port, normalized_url = _permitted_url(destination)
    except (ValueError, OutboundDenied):
        return None, {"followed": False, "decision": "invalid_or_unsupported_destination"}

    source_scheme = urlsplit(current_url).scheme.lower()
    metadata: dict[str, Any] = {
        "destination_hostname": hostname,
        "destination_scheme": scheme,
        "destination_port": port,
        "followed": False,
    }
    if source_scheme == "https" and scheme == "http":
        metadata["decision"] = "https_downgrade_blocked"
        return None, metadata
    try:
        in_scope = bool(scope_validator(hostname))
    except Exception:
        in_scope = False
    if not in_scope:
        metadata["decision"] = "destination_outside_active_scope"
        return None, metadata
    metadata["followed"] = True
    metadata["decision"] = "same_or_explicitly_scoped_destination"
    return normalized_url, metadata


def _title_and_technologies(body: bytes, content_type: str | None, headers: dict[str, str]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    signals = _html_signals(body, content_type)
    return signals, detect_technologies(headers, signals)


class ScopeAwareTransport:
    """Scope-checked DNS/TLS/HTTP observer using IP-pinned connections.

    The supplied scope validator must consult the current project authorization
    and exact-host grants. It is evaluated before DNS, each connection, and every
    redirect. The class refuses to operate without that dependency.
    """

    def __init__(
        self,
        authorized_hostname: str,
        scope_validator: ScopeValidator,
        *,
        resolver: Any | None = None,
        network_backend: Any | None = None,
        operation_check: OperationCheck | None = None,
    ) -> None:
        if not callable(scope_validator):
            raise ValueError("A current project-scope validator is required.")
        try:
            self.authorized_hostname = canonicalize_hostname(authorized_hostname)
        except InvalidScopeHostname as exc:
            raise OutboundDenied("An exact, canonical hostname scope is required.") from exc
        self._scope_validator = scope_validator
        self._resolver = resolver
        self._test_orchestration_backend = network_backend
        self._operation_check = operation_check
        self._assert_active_scope(self.authorized_hostname)

    def _check_operation(self) -> None:
        if self._operation_check is not None:
            self._operation_check()

    def _validate_current_scope(self, hostname: str) -> bool:
        try:
            canonical = canonicalize_hostname(hostname)
        except InvalidScopeHostname:
            return False
        self._check_operation()
        try:
            active = bool(self._scope_validator(canonical))
        except OutboundDenied:
            raise
        except Exception as exc:
            raise OutboundDenied("Could not verify current project authorization scope.") from exc
        self._check_operation()
        return active

    def _assert_active_scope(self, hostname: str) -> str:
        try:
            canonical = canonicalize_hostname(hostname)
        except InvalidScopeHostname as exc:
            raise OutboundDenied("Target is not a permitted fully qualified hostname.") from exc
        if not self._validate_current_scope(canonical):
            raise OutboundDenied("Target is not covered by active exact-host project scope.")
        return canonical

    def _resolve_scoped(self, hostname: str, *, deadline: float) -> DNSObservation:
        target = self._assert_active_scope(hostname)
        # Internal redirect targets must be actively scoped too. No target may
        # be inferred from DNS, HTTP content, or user-controlled response data.
        # Recheck before and after each bounded DNS query so a scope revocation
        # or cancellation cannot carry on to a later network operation.
        dns_deadline = _bounded_deadline(DNS_OBSERVATION_TIMEOUT_SECONDS, deadline)
        resolved = resolve_public_target(
            target,
            self._resolver,
            deadline=dns_deadline,
            check_callback=lambda: self._assert_active_scope(target),
        )
        self._assert_active_scope(target)
        return resolved

    def resolve(self, hostname: str | None = None, *, deadline: float | None = None) -> DNSObservation:
        target = self._assert_active_scope(hostname or self.authorized_hostname)
        observation_deadline = _bounded_deadline(DNS_OBSERVATION_TIMEOUT_SECONDS, deadline)
        with _outbound_slot(observation_deadline):
            return self._resolve_scoped(target, deadline=observation_deadline)

    def resolve_dns_records(self, *, deadline: float | None = None) -> DNSObservation:
        return self.resolve(self.authorized_hostname, deadline=deadline)

    def inspect_tls(self, *, deadline: float | None = None) -> dict[str, Any]:
        hostname = self._assert_active_scope(self.authorized_hostname)
        deadline = _bounded_deadline(TLS_OBSERVATION_TIMEOUT_SECONDS, deadline)
        with _outbound_slot(deadline):
            resolved = self._resolve_scoped(hostname, deadline=deadline)
            with _outbound_request(
                hostname,
                deadline,
                check_callback=lambda: self._assert_active_scope(hostname),
            ):
                return self._inspect_tls_resolved(hostname, resolved, deadline)

    def _inspect_tls_resolved(self, hostname: str, resolved: DNSObservation, deadline: float) -> dict[str, Any]:
        base_backend = self._test_orchestration_backend or httpcore.SyncBackend()
        last_error = "tls_handshake_failed"
        for address in resolved.addresses:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            self._assert_active_scope(hostname)
            try:
                raw = base_backend.connect_tcp(address, 443, timeout=min(remaining, CONNECT_TIMEOUT_SECONDS))
                try:
                    self._assert_active_scope(hostname)
                    handshake_remaining = deadline - time.monotonic()
                    if handshake_remaining <= 0:
                        last_error = "tls_handshake_deadline_exceeded"
                        continue
                    observed_stream = raw.start_tls(
                        ssl_context=_ssl_context(verify=False),
                        server_hostname=hostname,
                        timeout=min(handshake_remaining, CONNECT_TIMEOUT_SECONDS),
                    )
                    ssl_object = observed_stream.get_extra_info("ssl_object")
                    metadata = _certificate_metadata(ssl_object, validated=False, peer_ip=address)
                    observed_stream.close()
                    if metadata is None:
                        last_error = "peer_certificate_unavailable"
                        continue
                    # Validate the same pinned destination in a separate TLS
                    # handshake. The observational handshake never sends HTTP.
                    self._assert_active_scope(hostname)
                    try:
                        verify_connect_timeout = deadline - time.monotonic()
                        if verify_connect_timeout <= 0:
                            raise httpcore.ConnectTimeout("TLS validation deadline exceeded.")
                        verify_raw = base_backend.connect_tcp(
                            address,
                            443,
                            timeout=min(verify_connect_timeout, CONNECT_TIMEOUT_SECONDS),
                        )
                        try:
                            self._assert_active_scope(hostname)
                            verify_handshake_timeout = deadline - time.monotonic()
                            if verify_handshake_timeout <= 0:
                                raise httpcore.ConnectTimeout("TLS validation deadline exceeded.")
                            verify_stream = verify_raw.start_tls(
                                ssl_context=_ssl_context(verify=True),
                                server_hostname=hostname,
                                timeout=min(verify_handshake_timeout, CONNECT_TIMEOUT_SECONDS),
                            )
                            verify_stream.close()
                            metadata["certificate_validated"] = True
                        finally:
                            verify_raw.close()
                    except Exception:
                        metadata["certificate_validated"] = False
                    self._assert_active_scope(hostname)
                    metadata["hostname"] = hostname
                    return metadata
                finally:
                    raw.close()
            except OutboundDenied:
                raise
            except Exception:
                last_error = "tls_handshake_failed"
        return {"hostname": hostname, "error": last_error, "observed_at": datetime.now(timezone.utc).isoformat()}

    def fetch_http_metadata(self, *, deadline: float | None = None) -> dict[str, Any]:
        hostname = self._assert_active_scope(self.authorized_hostname)
        deadline = _bounded_deadline(HTTP_OBSERVATION_TIMEOUT_SECONDS, deadline)
        with _outbound_slot(deadline):
            return self._fetch_http_metadata_in_slot(hostname, deadline)

    def _fetch_http_metadata_in_slot(self, hostname: str, deadline: float) -> dict[str, Any]:
        attempts: list[str] = []
        for scheme in ("https", "http"):
            if time.monotonic() >= deadline:
                break
            url = urlunsplit((scheme, hostname, "/", "", ""))
            try:
                result = self._fetch_url(url, attempts, deadline)
                result["hostname"] = hostname
                return result
            except OutboundDenied:
                raise
            except (httpx.HTTPError, OSError, ValueError):
                attempts.append(f"{scheme}_request_failed")
        return {
            "hostname": hostname,
            "status_code": None,
            "error": "no_permitted_http_endpoint_responded",
            "attempt_errors": attempts,
            "observed_at": datetime.now(timezone.utc).isoformat(),
        }

    def _fetch_url(self, start_url: str, attempt_errors: list[str], deadline: float) -> dict[str, Any]:
        current_url = start_url
        redirect_history: list[dict[str, Any]] = []
        overall_start = time.monotonic()
        tls_metadata: dict[str, Any] | None = None

        for hop in range(MAX_HTTP_REDIRECTS + 1):
            scheme, hostname, port, normalized_url = _permitted_url(current_url)
            self._assert_active_scope(hostname)
            resolved = self._resolve_scoped(hostname, deadline=deadline)
            transport = _PinnedHTTPTransport(
                hostname,
                resolved.addresses,
                self._validate_current_scope,
                ssl_context=_ssl_context(verify=True),
                base_backend=self._test_orchestration_backend,
                deadline=deadline,
            )
            backend = transport.backend
            timeout = httpx.Timeout(
                READ_TIMEOUT_SECONDS,
                connect=CONNECT_TIMEOUT_SECONDS,
                read=READ_TIMEOUT_SECONDS,
                write=READ_TIMEOUT_SECONDS,
                pool=1.0,
            )
            try:
                with httpx.Client(
                    transport=transport,
                    timeout=timeout,
                    follow_redirects=False,
                    trust_env=False,
                    headers={
                        "User-Agent": "GhostScan-Passive/1.0",
                        "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.1",
                        "Accept-Encoding": "identity",
                        "Connection": "close",
                    },
                ) as client:
                    with _outbound_request(
                        hostname,
                        deadline,
                        check_callback=lambda: self._assert_active_scope(hostname),
                    ), client.stream("GET", normalized_url) as response:
                        self._assert_active_scope(hostname)
                        safe_headers = _safe_headers(response.headers)
                        tls_metadata = _certificate_metadata(
                            backend.last_tls_stream.get_extra_info("ssl_object") if backend.last_tls_stream else None,
                            validated=True,
                            peer_ip=backend.last_peer_ip,
                        ) if scheme == "https" and backend.last_tls_stream else None
                        if tls_metadata is not None:
                            tls_metadata["hostname"] = hostname
                        content_type = response.headers.get("content-type")
                        body, body_truncated = _bounded_body(
                            response,
                            check_callback=lambda: self._assert_active_scope(hostname),
                        )
                        self._assert_active_scope(hostname)
                        html, technologies = _title_and_technologies(body, content_type, safe_headers)
                        security_headers = {key: safe_headers[key] for key in SECURITY_HEADER_NAMES if key in safe_headers}
                        missing_security_headers = [key for key in SECURITY_HEADER_NAMES if key not in safe_headers]
                        redirect_info: dict[str, Any] | None = None
                        location = response.headers.get("location")
                        if response.status_code in REDIRECT_STATUSES and location is not None:
                            next_url, redirect_info = _redirect_decision(normalized_url, location, self._validate_current_scope)
                            redirect_info["status_code"] = response.status_code
                            redirect_history.append(redirect_info)
                            if next_url and hop < MAX_HTTP_REDIRECTS:
                                # Validate the destination and all its DNS data
                                # before the next connection is attempted.
                                _, next_host, _, _ = _permitted_url(next_url)
                                self._assert_active_scope(next_host)
                                current_url = next_url
                                continue
                            if next_url and hop >= MAX_HTTP_REDIRECTS:
                                redirect_info["followed"] = False
                                redirect_info["decision"] = "redirect_limit_reached"
                        return {
                            "status_code": response.status_code,
                            "headers": safe_headers,
                            "content_type": safe_headers.get("content-type"),
                            "web_server": safe_headers.get("server"),
                            "connected_hostname": hostname,
                            "peer_ip": backend.last_peer_ip,
                            "page_title": html["page_title"],
                            "html_metadata": {
                                "generator": html["generator"],
                                "script_paths": html["script_paths"],
                                "markers": html["markers"],
                            },
                            "security_headers": security_headers,
                            "missing_security_headers": missing_security_headers,
                            "technologies": technologies,
                            "tls": tls_metadata,
                            "redirect": redirect_info,
                            "redirect_history": redirect_history,
                            "response_bytes_observed": len(body),
                            "response_body_truncated": body_truncated,
                            "response_time_ms": round((time.monotonic() - overall_start) * 1000, 2),
                            "observed_at": datetime.now(timezone.utc).isoformat(),
                        }
            finally:
                transport.close()
        raise httpx.TransportError("Redirect processing ended without a response.")
