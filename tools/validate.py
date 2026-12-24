#!/usr/bin/env python3
"""Dependency-free validator for Headwater community redistributable templates.

Usage:
    python3 tools/validate.py <template.json> [<template.json> ...]
    python3 tools/validate.py --all          # validate every file in templates/
    python3 tools/validate.py --schema       # also check schema/template.schema.json is valid JSON

Exit code 0 means all templates are valid; 1 means at least one error was found.

This validator enforces the same constraints as schema/template.schema.json,
including the conditional (allOf/if/then) rules. CI additionally validates
templates against the schema with the reference `jsonschema` library to catch
any drift between the two. Field bounds (minLength, maxLength, patterns)
mirror the schema. The schema file is the formal specification; this script
is the dependency-free executable check for local use.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

SCHEMA_VERSIONS = {1, 2}

VALID_CATEGORIES = {"runtime", "driver", "library", "tool", "other"}
VALID_PLATFORMS = {"windows", "linux", "macos"}
VALID_SOURCE_TYPES = {"server", "url", "manual"}
VALID_INSTALL_MODES = {"native", "proton-prefix"}
VALID_DETECTION_TYPES = {"file", "registry", "command", "proton-file"}
VALID_PACKAGE_FORMATS = {"tar", "deb", "rpm", "appimage"}
BUILTIN_DETECTION_TYPES = {"file", "command"}

# All patterns use \A...\Z (absolute start/end) instead of ^...$ because
# Python's $ matches before a trailing newline, which would allow values
# like "abc\n" to pass exact-match validation. \Z matches only at the
# absolute end of the string.
TEMPLATE_ID_PATTERN = re.compile(r"\A[a-z0-9][a-z0-9-]{1,62}[a-z0-9]\Z")
SHA256_PATTERN = re.compile(r"\A[a-fA-F0-9]{64}\Z")
# Case-sensitive, no spaces, non-empty domain — mirrors schema pattern
HTTPS_URL_PATTERN = re.compile(r"\Ahttps://[^\s]+\Z")

# Field bounds mirrored from schema/template.schema.json
BOUNDS = {
    "id": (3, 64),
    "name": (1, 200),
    "version": (1, 100),
    "publisher": (1, 200),
    "description": (1, 2000),
    "notes": (0, 4000),
    "installCommand": (0, 2000),
    "detectionValue": (1, 2000),
    "objectId": (1, None),
}

REQUIRED_TOP_LEVEL_FIELDS = {
    "schemaVersion",
    "id",
    "name",
    "version",
    "publisher",
    "description",
    "category",
    "platforms",
}

OPTIONAL_TOP_LEVEL_FIELDS = {"notes"}

REQUIRED_PLATFORM_FIELDS = {
    "platform",
    "sourceType",
    "installMode",
    "detectionType",
    "detectionValue",
}

OPTIONAL_PLATFORM_FIELDS = {
    "hostPlatform",
    "objectId",
    "downloadUrl",
    "sha256",
    "size",
    "installCommand",
    "packageFormat",
}

FILE_PLACEHOLDER = "{file}"


class ValidationError:
    """A single validation error tied to a template path and field."""

    def __init__(self, path: str, field: str, message: str) -> None:
        self.path = path
        self.field = field
        self.message = message

    def __str__(self) -> str:
        return f"{self.path}: {self.field}: {self.message}"


def _err(path: str, field: str, message: str) -> ValidationError:
    return ValidationError(path, field, message)


def _is_str(value: object) -> bool:
    return isinstance(value, str)


def _is_int(value: object) -> bool:
    """True for integers, matching JSON Schema draft 2020-12 semantics.

    Booleans are excluded (Python: bool is a subclass of int). Integral
    floats (e.g. 1.0) are accepted because JSON Schema treats them as
    integers; non-integral floats (e.g. 1.5) are rejected.
    """
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    if isinstance(value, float) and value.is_integer():
        return True
    return False


def _check_string_field(
    errors: list[ValidationError],
    path: str,
    data: dict,
    field: str,
    *,
    required: bool,
) -> str | None:
    """Validate a string field in `data`. Returns the string value or None.

    Semantics match JSON Schema: an absent optional field is valid; a present
    field (even optional) must not be null and must be a string within bounds.
    """
    if field not in data:
        if required:
            errors.append(_err(path, field, "missing required field"))
        return None
    value = data[field]
    if value is None:
        errors.append(_err(path, field, "must not be null"))
        return None
    if not _is_str(value):
        errors.append(
            _err(path, field, f"must be a string; got {type(value).__name__}")
        )
        return None
    min_len, max_len = BOUNDS.get(field, (0, None))
    if required and not value.strip():
        errors.append(_err(path, field, "must be a non-empty string"))
        return None
    if len(value) < min_len:
        errors.append(_err(path, field, f"must be at least {min_len} characters"))
        return None
    if max_len is not None and len(value) > max_len:
        errors.append(_err(path, field, f"must be at most {max_len} characters"))
        return None
    return value


def _check_enum_field(
    errors: list[ValidationError],
    path: str,
    data: dict,
    field: str,
    valid_values: set[str],
    *,
    required: bool,
) -> str | None:
    """Validate an enum field in `data`. Returns the string value or None.

    Semantics match JSON Schema: an absent optional field is valid; a present
    field (even optional) must not be null and must be a valid enum value.
    """
    if field not in data:
        if required:
            errors.append(_err(path, field, "missing required field"))
        return None
    value = data[field]
    if value is None:
        errors.append(_err(path, field, "must not be null"))
        return None
    if not _is_str(value):
        errors.append(
            _err(path, field, f"must be a string; got {type(value).__name__}")
        )
        return None
    if value not in valid_values:
        errors.append(
            _err(path, field, f"must be one of {sorted(valid_values)}; got {value!r}")
        )
        return None
    return value


def validate_template(data: object, path: str) -> list[ValidationError]:
    """Validate a parsed template object. Returns a list of errors."""
    errors: list[ValidationError] = []

    if not isinstance(data, dict):
        return [_err(path, "<root>", "template must be a JSON object")]

    # --- Unknown top-level fields ---
    for field in sorted(set(data.keys()) - REQUIRED_TOP_LEVEL_FIELDS - OPTIONAL_TOP_LEVEL_FIELDS):
        errors.append(_err(path, field, "unknown field"))

    # --- schemaVersion: must be integer 1 or 2 (not null, not bool, not float, not string) ---
    schema_version: int | None = None
    if "schemaVersion" not in data:
        errors.append(_err(path, "schemaVersion", "missing required field"))
    else:
        raw_version = data["schemaVersion"]
        if raw_version is None:
            errors.append(_err(path, "schemaVersion", "must not be null"))
        elif not _is_int(raw_version):
            errors.append(
                _err(path, "schemaVersion", f"must be an integer; got {type(raw_version).__name__}")
            )
        elif raw_version not in SCHEMA_VERSIONS:
            errors.append(
                _err(path, "schemaVersion", f"unsupported schemaVersion {raw_version!r}; expected one of {sorted(SCHEMA_VERSIONS)}")
            )
        else:
            schema_version = int(raw_version)

    # --- id: string, pattern, bounds ---
    template_id = _check_string_field(errors, path, data, "id", required=True)
    if template_id is not None and not TEMPLATE_ID_PATTERN.match(template_id):
        errors.append(
            _err(
                path,
                "id",
                "must be 3-64 chars of lowercase alphanumeric and hyphens, "
                "starting and ending with an alphanumeric",
            )
        )

    # --- Simple required string fields ---
    for field in ("name", "version", "publisher", "description"):
        _check_string_field(errors, path, data, field, required=True)

    # --- Optional notes (null rejected when present, matching the schema) ---
    _check_string_field(errors, path, data, "notes", required=False)

    # --- category enum ---
    _check_enum_field(errors, path, data, "category", VALID_CATEGORIES, required=True)

    # --- Platforms ---
    if "platforms" not in data:
        errors.append(_err(path, "platforms", "missing required field"))
        return errors
    platforms = data["platforms"]
    if platforms is None:
        errors.append(_err(path, "platforms", "must not be null"))
        return errors
    if not isinstance(platforms, list):
        errors.append(_err(path, "platforms", f"must be an array; got {type(platforms).__name__}"))
        return errors
    if len(platforms) == 0:
        errors.append(_err(path, "platforms", "must contain at least one platform configuration"))
        return errors

    seen_platform_keys: set[tuple[str, str]] = set()
    for index, platform_entry in enumerate(platforms):
        entry_path = f"{path} -> platforms[{index}]"
        errors.extend(
            _validate_platform(platform_entry, entry_path, seen_platform_keys, schema_version)
        )

    return errors


def _validate_platform(
    entry: object,
    path: str,
    seen_platform_keys: set[tuple[str, str]],
    schema_version: int | None,
) -> list[ValidationError]:
    errors: list[ValidationError] = []

    if not isinstance(entry, dict):
        return [_err(path, "<root>", "platform entry must be a JSON object")]

    for field in sorted(set(entry.keys()) - REQUIRED_PLATFORM_FIELDS - OPTIONAL_PLATFORM_FIELDS):
        errors.append(_err(path, field, "unknown field"))

    # Platform (game target platform) — required enum
    platform = _check_enum_field(
        errors, path, entry, "platform", VALID_PLATFORMS, required=True
    )

    # hostPlatform — optional enum; defaults to platform when omitted.
    # Separates the game target platform from the host OS where installation
    # runs (e.g. a Windows game installed via Proton on a Linux host).
    host_platform = _check_enum_field(
        errors, path, entry, "hostPlatform", VALID_PLATFORMS, required=False
    )
    effective_host = host_platform if host_platform is not None else platform

    # Uniqueness on (platform, effective_host) pair
    if platform is not None and effective_host is not None:
        key = (platform, effective_host)
        if key in seen_platform_keys:
            errors.append(
                _err(
                    path,
                    "platform",
                    f"duplicate platform configuration for target {platform!r} "
                    f"on host {effective_host!r}",
                )
            )
        else:
            seen_platform_keys.add(key)

    # Source type — required enum
    source_type = _check_enum_field(
        errors, path, entry, "sourceType", VALID_SOURCE_TYPES, required=True
    )

    # Source-specific fields. Presence is checked by key, not truthiness:
    # an empty string or null still counts as "present" for omit rules,
    # matching JSON Schema semantics.
    has_object_id = "objectId" in entry
    has_download_url = "downloadUrl" in entry

    object_id = _check_string_field(errors, path, entry, "objectId", required=False)
    download_url = _check_string_field(errors, path, entry, "downloadUrl", required=False)

    if source_type == "server":
        if not has_object_id:
            errors.append(_err(path, "objectId", "required when sourceType is 'server'"))
        if has_download_url:
            errors.append(_err(path, "downloadUrl", "must be omitted when sourceType is 'server'"))
    elif source_type == "url":
        if not has_download_url:
            errors.append(_err(path, "downloadUrl", "required when sourceType is 'url'"))
        if has_object_id:
            errors.append(_err(path, "objectId", "must be omitted when sourceType is 'url'"))
    elif source_type == "manual":
        if has_object_id:
            errors.append(_err(path, "objectId", "must be omitted when sourceType is 'manual'"))
        if has_download_url:
            errors.append(_err(path, "downloadUrl", "must be omitted when sourceType is 'manual'"))

    if download_url is not None and not HTTPS_URL_PATTERN.match(download_url):
        errors.append(_err(path, "downloadUrl", "must be a valid HTTPS URL"))

    # SHA-256 format (null rejected when present, matching the schema)
    sha256 = _check_string_field(errors, path, entry, "sha256", required=False)
    if sha256 is not None and not SHA256_PATTERN.match(sha256):
        errors.append(_err(path, "sha256", "must be exactly 64 hexadecimal characters"))

    # Size: positive integer (not bool, not null when present)
    if "size" in entry:
        size = entry["size"]
        if size is None:
            errors.append(_err(path, "size", "must not be null"))
        elif not _is_int(size):
            errors.append(_err(path, "size", f"must be an integer; got {type(size).__name__}"))
        elif size < 1:
            errors.append(_err(path, "size", "must be a positive integer (bytes)"))

    # packageFormat — optional enum (schema v2 built-in native Linux packages)
    package_format = _check_enum_field(
        errors, path, entry, "packageFormat", VALID_PACKAGE_FORMATS, required=False
    )

    # Install mode — required enum
    install_mode = _check_enum_field(
        errors, path, entry, "installMode", VALID_INSTALL_MODES, required=True
    )

    # Detection type — required enum
    detection_type = _check_enum_field(
        errors, path, entry, "detectionType", VALID_DETECTION_TYPES, required=True
    )

    # Detection value — required non-empty string
    _check_string_field(
        errors, path, entry, "detectionValue", required=True
    )

    # installCommand: optional at the base level; required for custom installs,
    # must be empty/omitted for built-in package formats.
    install_command = _check_string_field(
        errors, path, entry, "installCommand", required=False
    )

    if package_format is not None:
        # --- Built-in package format rules (schema v2) ---
        if schema_version is not None and schema_version != 2:
            errors.append(
                _err(path, "packageFormat", "packageFormat requires schemaVersion 2")
            )
        if platform is not None and platform != "linux":
            errors.append(
                _err(path, "packageFormat", "packageFormat requires Linux target platform")
            )
        if effective_host is not None and effective_host != "linux":
            errors.append(
                _err(path, "packageFormat", "packageFormat requires Linux host platform")
            )
        if install_mode is not None and install_mode != "native":
            errors.append(
                _err(path, "packageFormat", "packageFormat requires native install mode")
            )
        if source_type == "manual":
            errors.append(
                _err(path, "packageFormat", "packageFormat requires a URL or server source")
            )
        if sha256 is None:
            errors.append(
                _err(path, "sha256", "sha256 is required for built-in package formats")
            )
        if install_command is not None and install_command:
            errors.append(
                _err(path, "installCommand", "installCommand must be empty for built-in formats")
            )
        if detection_type is not None and detection_type not in BUILTIN_DETECTION_TYPES:
            errors.append(
                _err(
                    path,
                    "packageFormat",
                    f"packageFormat supports file or command detection; got {detection_type!r}",
                )
            )
    else:
        # --- Custom install command rules ---
        if install_command is None:
            errors.append(
                _err(path, "installCommand", "missing required field")
            )
        elif not install_command:
            errors.append(
                _err(path, "installCommand", "must be a non-empty string")
            )
        else:
            if "\n" in install_command or "\r" in install_command:
                errors.append(_err(path, "installCommand", "must not contain newlines"))
            count = install_command.count(FILE_PLACEHOLDER)
            if count == 0:
                errors.append(
                    _err(path, "installCommand", f"must contain the {FILE_PLACEHOLDER} placeholder")
                )
            elif count > 1:
                errors.append(
                    _err(
                        path,
                        "installCommand",
                        f"must contain the {FILE_PLACEHOLDER} placeholder exactly once; found {count}",
                    )
                )

    # proton-prefix only works on a Linux host
    if install_mode == "proton-prefix" and effective_host is not None and effective_host != "linux":
        errors.append(
            _err(
                path,
                "installMode",
                f"'proton-prefix' is only valid on a Linux host; "
                f"effective host platform is {effective_host!r} "
                f"(platform={platform!r}, hostPlatform={entry.get('hostPlatform')!r})",
            )
        )

    # registry detection only works on a Windows host
    if detection_type == "registry" and effective_host is not None and effective_host != "windows":
        errors.append(
            _err(
                path,
                "detectionType",
                f"'registry' detection is only valid on a Windows host; "
                f"effective host platform is {effective_host!r}",
            )
        )

    # proton-file detection only works on a Linux host
    if detection_type == "proton-file" and effective_host is not None and effective_host != "linux":
        errors.append(
            _err(
                path,
                "detectionType",
                f"'proton-file' detection is only valid on a Linux host; "
                f"effective host platform is {effective_host!r}",
            )
        )

    return errors


def validate_file(file_path: Path) -> list[ValidationError]:
    """Load and validate a single template file."""
    path_str = str(file_path)
    try:
        text = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        return [_err(path_str, "<file>", f"cannot read file: {exc}")]

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        return [_err(path_str, "<json>", f"invalid JSON: {exc}")]

    return validate_template(data, path_str)


def validate_unique_ids(files: list[Path]) -> list[ValidationError]:
    """Check that template IDs are unique across all files."""
    errors: list[ValidationError] = []
    seen: dict[str, Path] = {}
    for file_path in files:
        try:
            data = json.loads(file_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict):
            continue
        template_id = data.get("id")
        if not isinstance(template_id, str):
            continue
        if template_id in seen:
            errors.append(
                _err(
                    str(file_path),
                    "id",
                    f"duplicate template id {template_id!r} (already used in {seen[template_id]})",
                )
            )
        else:
            seen[template_id] = file_path
    return errors


def main(argv: list[str]) -> int:
    repo_root = Path(__file__).resolve().parent.parent
    templates_dir = repo_root / "templates"

    args = argv[1:]
    if not args:
        print(__doc__.strip(), file=sys.stderr)
        return 1

    check_schema = "--schema" in args
    args = [a for a in args if a != "--schema"]

    if "--all" in args:
        files = sorted(templates_dir.glob("*.json"))
    else:
        files = [Path(a) for a in args]

    if not files:
        print("no template files found", file=sys.stderr)
        return 1

    all_errors: list[ValidationError] = []

    if check_schema:
        schema_path = repo_root / "schema" / "template.schema.json"
        try:
            json.loads(schema_path.read_text(encoding="utf-8"))
            print(f"OK  {schema_path} (valid JSON syntax)")
        except (OSError, json.JSONDecodeError) as exc:
            all_errors.append(_err(str(schema_path), "<json>", f"invalid schema JSON: {exc}"))

    for file_path in files:
        errors = validate_file(file_path)
        if errors:
            all_errors.extend(errors)
        else:
            print(f"OK  {file_path}")

    all_errors.extend(validate_unique_ids(files))

    if all_errors:
        print(f"\n{len(all_errors)} validation error(s):", file=sys.stderr)
        for error in all_errors:
            print(f"  {error}", file=sys.stderr)
        return 1

    print(f"\nAll {len(files)} template(s) valid.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
