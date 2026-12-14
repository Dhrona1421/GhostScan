"""Shared policy and hard-closed gate for outbound scan execution.

Do not make this configurable with an environment variable. Independent
security review and an explicit code review must approve any future enablement.
"""

from app.models.scan_job import ScanType

SUPPORTED_SCAN_TYPES = frozenset(
    {
        ScanType.DNS_LOOKUP,
        ScanType.SSL_INSPECTION,
        ScanType.HTTP_FINGERPRINT,
        ScanType.FULL_RECON,
    }
)


def scan_execution_available() -> bool:
    """Return whether outbound observations may be submitted or executed.

    This gate is intentionally hard-closed. Scope-aware transport and worker
    code can be reviewed and tested with synthetic transports, but no API
    request or queued Celery task may perform network observations yet.
    """
    return False
