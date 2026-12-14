"""Strict, bounded CSV parsing for manual generic inventory imports.

Imports create static inventory records only. They never create scopes, queue
scan work, resolve names, or contact any target.
"""

import csv
import io

from pydantic import ValidationError

from app.schemas.asset import AssetCreate

MAX_ASSET_IMPORT_BYTES = 1_048_576
MAX_ASSET_IMPORT_ROWS = 1_000
_REQUIRED_COLUMNS = {"asset_type", "value"}
_OPTIONAL_COLUMNS = {"tags", "notes", "risk_level"}


class AssetImportLimitExceeded(ValueError):
    """Raised when an import exceeds a configured resource bound."""


class AssetImportFormatError(ValueError):
    """Raised when an uploaded CSV cannot be safely interpreted."""


def _validation_message(error: ValidationError) -> str:
    first_error = error.errors(include_url=False)[0]
    field = ".".join(str(part) for part in first_error["loc"])
    return f"{field}: {first_error['msg']}" if field else first_error["msg"]


def parse_asset_csv(content: bytes) -> list[AssetCreate]:
    """Parse and validate the entire bounded CSV before the caller writes rows."""
    if len(content) > MAX_ASSET_IMPORT_BYTES:
        raise AssetImportLimitExceeded(
            f"CSV file must be no larger than {MAX_ASSET_IMPORT_BYTES // 1024} KiB."
        )
    if not content:
        raise AssetImportFormatError("CSV file is empty.")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AssetImportFormatError("CSV must be UTF-8 encoded.") from exc
    if "\x00" in text:
        raise AssetImportFormatError("CSV must not contain NUL characters.")

    reader = csv.DictReader(
        io.StringIO(text, newline=""), restkey="__extra_columns__", strict=True
    )
    original_headers = reader.fieldnames
    if not original_headers:
        raise AssetImportFormatError("CSV must include a header row.")

    headers = [
        header.strip().lower() if header is not None else ""
        for header in original_headers
    ]
    if any(not header for header in headers):
        raise AssetImportFormatError("CSV headers must not be empty.")
    if len(set(headers)) != len(headers):
        raise AssetImportFormatError("CSV contains duplicate column headers.")
    missing = _REQUIRED_COLUMNS - set(headers)
    if missing:
        raise AssetImportFormatError(
            "CSV is missing required column(s): " + ", ".join(sorted(missing)) + "."
        )
    unknown = set(headers) - _REQUIRED_COLUMNS - _OPTIONAL_COLUMNS
    if unknown:
        raise AssetImportFormatError(
            "CSV contains unsupported column(s): " + ", ".join(sorted(unknown)) + "."
        )
    reader.fieldnames = headers

    parsed: list[AssetCreate] = []
    try:
        for row_number, row in enumerate(reader, start=2):
            if row_number - 1 > MAX_ASSET_IMPORT_ROWS:
                raise AssetImportLimitExceeded(
                    f"CSV may contain at most {MAX_ASSET_IMPORT_ROWS} data rows."
                )
            if row is None:
                continue
            extra = row.pop("__extra_columns__", None)
            if extra is not None:
                raise AssetImportFormatError(
                    f"Row {row_number}: contains more values than the header."
                )
            if not any((value or "").strip() for value in row.values()):
                continue

            asset_type = (row.get("asset_type") or "").strip().lower()
            value = row.get("value") or ""
            raw_tags = row.get("tags") or ""
            tags = [tag.strip() for tag in raw_tags.split("|") if tag.strip()]
            risk_level = (row.get("risk_level") or "info").strip().lower()
            notes = row.get("notes") or None
            try:
                parsed.append(
                    AssetCreate.model_validate(
                        {
                            "asset_type": asset_type,
                            "value": value,
                            "tags": tags or None,
                            "notes": notes,
                            "risk_level": risk_level,
                        }
                    )
                )
            except ValidationError as exc:
                raise AssetImportFormatError(
                    f"Row {row_number}: {_validation_message(exc)}"
                ) from exc
    except csv.Error as exc:
        raise AssetImportFormatError(f"CSV parsing failed: {exc}") from exc

    if not parsed:
        raise AssetImportFormatError("CSV contains no inventory rows.")
    return parsed
