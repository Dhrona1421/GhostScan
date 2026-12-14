from __future__ import annotations

from datetime import datetime, timedelta, timezone
import threading
import time

import dns.resolver
import httpcore
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.x509.oid import NameOID

from app.services.safe_transport import (
    DNSResolutionError,
    MAX_TLS_CHAIN_CERTIFICATES,
    MAX_TLS_SAN_ENTRIES,
    OutboundDenied,
    ScopeAwareTransport,
    _CapturedNetworkStream,
    _PinnedNetworkBackend,
    _certificate_metadata,
    _chain_certificate_metadata,
    _NEXT_REQUEST_BY_HOST,
    _RATE_LOCK,
    _outbound_request,
    _outbound_slot,
    detect_technologies,
    resolve_public_target,
    validate_public_address,
)


_TEST_KEY = ed25519.Ed25519PrivateKey.generate()
_TEST_NAME = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "example.com")])
_TEST_CERT = (
    x509.CertificateBuilder()
    .subject_name(_TEST_NAME)
    .issuer_name(_TEST_NAME)
    .public_key(_TEST_KEY.public_key())
    .serial_number(x509.random_serial_number())
    .not_valid_before(datetime.now(timezone.utc) - timedelta(days=1))
    .not_valid_after(datetime.now(timezone.utc) + timedelta(days=30))
    .add_extension(x509.SubjectAlternativeName([x509.DNSName("example.com")]), critical=False)
    .sign(_TEST_KEY, algorithm=None)
)
_TEST_CERT_DER = _TEST_CERT.public_bytes(serialization.Encoding.DER)
_TEST_CERT_PEM = _TEST_CERT.public_bytes(serialization.Encoding.PEM)
_LARGE_SAN_CERT_DER = (
    x509.CertificateBuilder()
    .subject_name(_TEST_NAME)
    .issuer_name(_TEST_NAME)
    .public_key(_TEST_KEY.public_key())
    .serial_number(x509.random_serial_number())
    .not_valid_before(datetime.now(timezone.utc) - timedelta(days=1))
    .not_valid_after(datetime.now(timezone.utc) + timedelta(days=30))
    .add_extension(
        x509.SubjectAlternativeName([x509.DNSName(f"host-{index}.example.com") for index in range(205)]),
        critical=False,
    )
    .sign(_TEST_KEY, algorithm=None)
    .public_bytes(serialization.Encoding.DER)
)


class FakeCertificate:
    def public_bytes(self):
        return _TEST_CERT_PEM


class FakeRRset(list):
    ttl = 120


class FakeAnswer:
    def __init__(self, values):
        self.rrset = FakeRRset(values) if values else None


class FakeResolver:
    def __init__(self, answers=None, errors=None):
        self.answers = answers or {}
        self.errors = errors or {}
        self.calls = []

    def resolve(self, hostname, record_type, **kwargs):
        self.calls.append((hostname, record_type, kwargs))
        error = self.errors.get(record_type)
        if error:
            raise error
        return FakeAnswer(self.answers.get(record_type, []))


class RebindingResolver(FakeResolver):
    """Returns one public answer, then a private one if re-resolved."""

    def resolve(self, hostname, record_type, **kwargs):
        answer = super().resolve(hostname, record_type, **kwargs)
        if record_type == "A":
            self.answers["A"] = ["127.0.0.1"]
        return answer


class FakeSSLObject:
    def version(self):
        return "TLSv1.3"

    def selected_alpn_protocol(self):
        return "http/1.1"

    def getpeercert(self, binary_form=False):
        return _TEST_CERT_DER if binary_form else {}

    def get_unverified_chain(self):
        return [FakeCertificate()]


class FakeNetworkStream:
    def __init__(self, response):
        self._response = bytearray(response)
        self.written = bytearray()
        self.sni = None
        self.closed = False

    def read(self, max_bytes, timeout=None):
        if not self._response:
            return b""
        chunk = bytes(self._response[:max_bytes])
        del self._response[:max_bytes]
        return chunk

    def write(self, buffer, timeout=None):
        value = bytes(buffer)
        self.written.extend(value)
        return len(value)

    def start_tls(self, ssl_context, server_hostname=None, timeout=None):
        self.sni = server_hostname
        return self

    def get_extra_info(self, info):
        if info == "ssl_object":
            return FakeSSLObject()
        return None

    def close(self):
        self.closed = True


class FakeNetworkBackend:
    def __init__(self, responses):
        self.responses = list(responses)
        self.connections = []

    def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        stream = FakeNetworkStream(self.responses.pop(0))
        self.connections.append({"host": host, "port": port, "stream": stream, "timeout": timeout})
        return stream


def _resolver(*, a=("8.8.8.8",), aaaa=(), **answers):
    configured = {"A": list(a), "AAAA": list(aaaa)}
    configured.update({key: list(value) for key, value in answers.items()})
    return FakeResolver(configured)


@pytest.mark.parametrize(
    "address",
    [
        "0.0.0.0",
        "127.0.0.1",
        "10.1.2.3",
        "100.64.0.1",
        "169.254.169.254",
        "192.0.2.1",
        "192.0.0.9",
        "192.88.99.1",
        "224.0.0.1",
        "255.255.255.255",
        "::",
        "::1",
        "fc00::1",
        "fe80::1",
        "2001:db8::1",
        "2001:1::1",
        "2001:20::1",
        "::ffff:127.0.0.1",
        "fe80::1%eth0",
    ],
)
def test_public_ip_policy_rejects_non_global_and_ambiguous_addresses(address):
    with pytest.raises(OutboundDenied):
        validate_public_address(address)


def test_public_ip_policy_accepts_public_ipv4_and_ipv6_literals():
    assert str(validate_public_address("8.8.8.8")) == "8.8.8.8"
    assert str(validate_public_address("2001:4860:4860::8888")) == "2001:4860:4860::8888"


def test_dns_resolution_validates_every_answer_and_keeps_original_ip_literals():
    resolver = _resolver(a=("8.8.8.8", "1.1.1.1"), aaaa=("2001:4860:4860::8888",))

    resolved = resolve_public_target("Example.com.", resolver)

    assert resolved.hostname == "example.com"
    assert set(resolved.addresses) == {"8.8.8.8", "1.1.1.1", "2001:4860:4860::8888"}
    assert len([call for call in resolver.calls if call[1] in {"A", "AAAA"}]) == 2
    assert resolved.as_dict()["_meta"]["resolved_addresses"] == list(resolved.addresses)


@pytest.mark.parametrize(
    "answers,errors",
    [
        ({"A": ["8.8.8.8", "127.0.0.1"], "AAAA": []}, {}),
        ({"A": ["8.8.8.8"], "AAAA": ["::1"]}, {}),
        ({"A": ["8.8.8.8"], "AAAA": []}, {"AAAA": RuntimeError("incomplete answer")}),
        ({"A": ["8.8.8.8"], "AAAA": []}, {"A": dns.resolver.NXDOMAIN()}),
    ],
)
def test_dns_resolution_fails_closed_on_mixed_or_incomplete_addresses(answers, errors):
    resolver = FakeResolver(answers=answers, errors=errors)
    with pytest.raises(DNSResolutionError):
        resolve_public_target("example.com", resolver)


def test_dns_resolution_rejects_more_addresses_than_the_bounded_limit():
    resolver = _resolver(a=tuple(f"8.8.8.{number}" for number in range(1, 17)), aaaa=())
    # The 16-address guard only rejects when a 17th distinct public answer is returned.
    resolver.answers["A"].append("1.1.1.1")
    with pytest.raises(DNSResolutionError):
        resolve_public_target("example.com", resolver)


def test_dns_resolution_rejects_truncated_address_sets_before_ignoring_answers():
    # The private answer sits beyond the metadata capture cap. The transport
    # must refuse an oversized address RRset instead of validating only a prefix.
    resolver = _resolver(a=("8.8.8.8",) * 64 + ("127.0.0.1",), aaaa=())

    with pytest.raises(DNSResolutionError):
        resolve_public_target("example.com", resolver)


def test_scope_is_checked_before_dns_and_failure_is_closed():
    resolver = _resolver()
    with pytest.raises(OutboundDenied):
        ScopeAwareTransport("example.com", lambda _: False, resolver=resolver)
    assert resolver.calls == []


def test_scope_revocation_between_dns_queries_stops_resolution():
    active = True

    class RevokingDNSResolver(FakeResolver):
        def resolve(self, hostname, record_type, **kwargs):
            nonlocal active
            answer = super().resolve(hostname, record_type, **kwargs)
            if record_type == "A":
                active = False
            return answer

    resolver = RevokingDNSResolver({"A": ["8.8.8.8"], "AAAA": []})
    transport = ScopeAwareTransport(
        "example.com",
        lambda hostname: hostname == "example.com" and active,
        resolver=resolver,
    )

    with pytest.raises(OutboundDenied):
        transport.resolve_dns_records()

    assert [call[1] for call in resolver.calls] == ["A"]


def test_cancellation_check_runs_between_dns_requests():
    resolver = _resolver()

    def stop_after_first_dns_request():
        if resolver.calls:
            raise OutboundDenied("test cancellation")

    transport = ScopeAwareTransport(
        "example.com",
        lambda hostname: hostname == "example.com",
        resolver=resolver,
        operation_check=stop_after_first_dns_request,
    )

    with pytest.raises(OutboundDenied, match="test cancellation"):
        transport.resolve_dns_records()

    assert [call[1] for call in resolver.calls] == ["A"]


def test_parent_deadline_prevents_dns_when_already_expired():
    resolver = _resolver()
    transport = ScopeAwareTransport(
        "example.com",
        lambda hostname: hostname == "example.com",
        resolver=resolver,
    )

    with pytest.raises(OutboundDenied):
        transport.resolve_dns_records(deadline=time.monotonic() - 1)

    assert resolver.calls == []


def test_out_of_scope_redirect_is_not_followed_or_persisted_verbatim():
    response = (
        b"HTTP/1.1 302 Found\r\n"
        b"Location: https://other.example.com/path?token=secret-value\r\n"
        b"Set-Cookie: session=private-value\r\n"
        b"Content-Length: 0\r\nConnection: close\r\n\r\n"
    )
    backend = FakeNetworkBackend([response])
    resolver = _resolver()
    transport = ScopeAwareTransport(
        "example.com",
        lambda hostname: hostname == "example.com",
        resolver=resolver,
        network_backend=backend,
    )

    result = transport.fetch_http_metadata()

    assert result["status_code"] == 302
    assert result["redirect"]["decision"] == "destination_outside_active_scope"
    assert result["redirect"]["destination_hostname"] == "other.example.com"
    assert len(backend.connections) == 1
    assert backend.connections[0]["host"] == "8.8.8.8"
    assert b"Host: example.com" in backend.connections[0]["stream"].written
    assert "location" not in result["headers"]
    assert "set-cookie" not in result["headers"]
    assert "secret-value" not in str(result)
    assert "private-value" not in str(result)
    assert backend.connections[0]["stream"].sni == "example.com"


def test_same_host_redirect_is_re_resolved_and_followed_only_when_scoped():
    first = (
        b"HTTP/1.1 301 Moved Permanently\r\n"
        b"Location: /inventory?secret=not-stored\r\n"
        b"Content-Length: 0\r\nConnection: close\r\n\r\n"
    )
    second = (
        b"HTTP/1.1 200 OK\r\n"
        b"Content-Type: text/html; charset=utf-8\r\n"
        b"Content-Length: 61\r\nConnection: close\r\n\r\n"
        b"<html><head><title>Inventory</title></head><body>ok</body></html>"
    )
    backend = FakeNetworkBackend([first, second])
    resolver = _resolver()
    transport = ScopeAwareTransport(
        "example.com",
        lambda hostname: hostname == "example.com",
        resolver=resolver,
        network_backend=backend,
    )

    result = transport.fetch_http_metadata()

    assert result["status_code"] == 200
    assert result["page_title"] == "Inventory"
    assert result["redirect_history"][0]["followed"] is True
    assert len(backend.connections) == 2
    assert all(connection["host"] == "8.8.8.8" for connection in backend.connections)
    assert all(b"Host: example.com" in connection["stream"].written for connection in backend.connections)
    assert "not-stored" not in str(result)
    assert result["missing_security_headers"]


def test_scope_revocation_during_connection_discards_the_http_observation():
    active = True
    response = b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"

    class RevokingBackend(FakeNetworkBackend):
        def connect_tcp(self, *args, **kwargs):
            nonlocal active
            stream = super().connect_tcp(*args, **kwargs)
            active = False
            return stream

    backend = RevokingBackend([response])
    transport = ScopeAwareTransport(
        "example.com",
        lambda hostname: hostname == "example.com" and active,
        resolver=_resolver(),
        network_backend=backend,
    )

    with pytest.raises(OutboundDenied):
        transport.fetch_http_metadata()

    assert len(backend.connections) == 1
    assert backend.connections[0]["stream"].written == b""


def test_dns_rebinding_after_resolution_cannot_change_the_pinned_connection():
    response = b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
    resolver = RebindingResolver({"A": ["8.8.8.8"], "AAAA": []})
    backend = FakeNetworkBackend([response])
    transport = ScopeAwareTransport(
        "example.com",
        lambda hostname: hostname == "example.com",
        resolver=resolver,
        network_backend=backend,
    )

    result = transport.fetch_http_metadata()

    assert result["status_code"] == 200
    assert len([call for call in resolver.calls if call[1] == "A"]) == 1
    assert backend.connections[0]["host"] == "8.8.8.8"


def test_tls_inspection_uses_pinned_ip_sni_and_captures_certificate_chain():
    backend = FakeNetworkBackend([b"", b""])
    transport = ScopeAwareTransport(
        "example.com",
        lambda hostname: hostname == "example.com",
        resolver=_resolver(),
        network_backend=backend,
    )

    result = transport.inspect_tls()

    assert result["hostname"] == "example.com"
    assert result["peer_ip"] == "8.8.8.8"
    assert result["tls_version"] == "TLSv1.3"
    assert result["certificate_validated"] is True
    assert result["subject_alt_names"] == ["example.com"]
    assert result["sha256_fingerprint"]
    assert result["certificate_chain_source"] == "peer_chain"
    assert len(result["certificate_chain"]) == 1
    assert len(backend.connections) == 2
    assert all(connection["host"] == "8.8.8.8" for connection in backend.connections)
    assert all(connection["port"] == 443 for connection in backend.connections)
    assert all(connection["stream"].sni == "example.com" for connection in backend.connections)


def test_tls_certificate_chain_and_san_metadata_are_bounded():
    class LargeSanSSLObject(FakeSSLObject):
        def getpeercert(self, binary_form=False):
            return _LARGE_SAN_CERT_DER if binary_form else {}

    metadata = _certificate_metadata(LargeSanSSLObject(), validated=False, peer_ip="8.8.8.8")
    assert metadata is not None
    assert len(metadata["subject_alt_names"]) == MAX_TLS_SAN_ENTRIES

    class InfiniteChainSSLObject:
        def __init__(self):
            self.yielded = 0

        def get_unverified_chain(self):
            def certificates():
                while True:
                    self.yielded += 1
                    yield FakeCertificate()
            return certificates()

    chain_ssl = InfiniteChainSSLObject()
    chain, source = _chain_certificate_metadata(chain_ssl)
    assert source == "peer_chain"
    assert len(chain) == MAX_TLS_CHAIN_CERTIFICATES
    assert chain_ssl.yielded == MAX_TLS_CHAIN_CERTIFICATES


def test_network_stream_enforces_an_absolute_wall_clock_deadline():
    class SlowStream:
        def read(self, max_bytes, timeout=None):
            delay = 0.03
            if timeout is not None and timeout < delay:
                time.sleep(timeout)
                raise httpcore.ReadTimeout("fake socket deadline")
            time.sleep(delay)
            return b"x"

        def write(self, buffer, timeout=None):
            time.sleep(min(timeout or 0.02, 0.03))

    backend = _PinnedNetworkBackend(
        "example.com",
        ("8.8.8.8",),
        lambda hostname: hostname == "example.com",
        deadline=time.monotonic() + 0.05,
    )
    stream = _CapturedNetworkStream(SlowStream(), backend)

    assert stream.read(1, timeout=1.0) == b"x"
    with pytest.raises(httpcore.ReadTimeout):
        stream.read(1, timeout=1.0)


def test_observation_semaphore_caps_process_local_concurrency():
    active = 0
    maximum = 0
    state_lock = threading.Lock()
    first_two_entered = threading.Event()
    release = threading.Event()
    errors = []

    def observe():
        nonlocal active, maximum
        try:
            with _outbound_slot(deadline=time.monotonic() + 2):
                with state_lock:
                    active += 1
                    maximum = max(maximum, active)
                    if active == 2:
                        first_two_entered.set()
                if not release.wait(timeout=2):
                    raise AssertionError("test did not release observation slots")
                with state_lock:
                    active -= 1
        except Exception as exc:  # pragma: no cover - asserted below
            errors.append(exc)

    threads = [threading.Thread(target=observe) for _ in range(3)]
    for thread in threads:
        thread.start()
    assert first_two_entered.wait(timeout=1)
    with state_lock:
        assert active == 2
    release.set()
    for thread in threads:
        thread.join(timeout=2)

    assert all(not thread.is_alive() for thread in threads)
    assert not errors
    assert maximum == 2


def test_same_host_requests_are_spaced_even_when_called_concurrently(monkeypatch):
    from app.services import safe_transport

    hostname = "rate-limit-test.invalid"
    with _RATE_LOCK:
        _NEXT_REQUEST_BY_HOST.pop(hostname, None)
    monkeypatch.setattr(safe_transport, "MIN_SECONDS_BETWEEN_HTTP_REQUESTS_PER_HOST", 0.025)
    starts = []
    errors = []

    def request():
        try:
            with _outbound_request(hostname, time.monotonic() + 1):
                starts.append(time.monotonic())
        except Exception as exc:  # pragma: no cover - asserted below
            errors.append(exc)

    threads = [threading.Thread(target=request) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=2)

    assert all(not thread.is_alive() for thread in threads)
    assert not errors
    assert len(starts) == 2
    assert max(starts) - min(starts) >= 0.02


def test_https_to_http_downgrade_is_blocked():
    from app.services.safe_transport import _redirect_decision

    next_url, metadata = _redirect_decision(
        "https://example.com/",
        "http://example.com/cleartext",
        lambda hostname: hostname == "example.com",
    )
    assert next_url is None
    assert metadata["decision"] == "https_downgrade_blocked"


def test_technology_fingerprints_include_evidence_and_are_not_findings():
    technologies = detect_technologies(
        {"server": "nginx/1.25.4", "x-powered-by": "PHP/8.2.3"},
        {"generator": "WordPress 6.5", "script_paths": ["/wp-content/themes/site.js"], "markers": []},
    )
    by_name = {entry["name"]: entry for entry in technologies}

    assert by_name["Nginx"]["version"] == "1.25.4"
    assert by_name["PHP"]["version"] == "8.2.3"
    assert by_name["WordPress"]["version"] == "6.5"
    assert all(entry["evidence"] and entry["confidence"] in {"low", "medium"} for entry in technologies)
    assert all("severity" not in entry and "finding" not in entry for entry in technologies)
