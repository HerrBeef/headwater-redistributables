#!/usr/bin/env python3
"""Dependency-free validator for Headwater community redistributable templates.

Usage:
    python3 tools/validate.py <template.json> [<template.json> ...]
    python3 tools/validate.py --all          # validate every file in templates/
    python3 tools/validate.py --schema       # also check schema/template.schema.json is valid JSON

Exit code 0 means all templates are valid; 1 means at least one error was found.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

SCHEMA_VERSION = 1

VALID_CATEGORIES = {"runtime", "driver", "library", "tool", "other"}
VALID_PLATFORMS = {"windows", "linux", "macos"}
VALID_SOURCE_TYPES = {"server", "url", "manual"}
VALID_INSTALL_MODES = {"native", "proton-prefix"}
VALID_DETECTION_TYPES = {"file", "registry", "command", "proton-file"}

TEMPLATE_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}[a-z0-9]$")
SHA256_PATTERN = re.compile(r"^[a-fA-F0-9]{64}$")
HTTPS_URL_PATTERN = re.compile(r"^https://[^\s]+$", re.IGNORECASE)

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
    "installCommand",
    "installMode",
    "detectionType",
    "detectionValue",
}

OPTIONAL_PLATFORM_FIELDS = {"objectId", "downloadUrl", "sha256", "size"}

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


def validate_template(data: object, path: str) -> list[ValidationError]:
    """Validate a parsed template object. Returns a list of errors."""
    errors: list[ValidationError] = []

    if not isinstance(data, dict):
        return [_err(path, "<root>", "template must be a JSON object")]

    # --- Top-level fields ---
    for field in sorted(REQUIRED_TOP_LEVEL_FIELDS - set(data.keys())):
        errors.append(_err(path, field, "missing required field"))

    for field in sorted(set(data.keys()) - REQUIRED_TOP_LEVEL_FIELDS - OPTIONAL_TOP_LEVEL_FIELDS):
        errors.append(_err(path, field, "unknown field"))

    schema_version = data.get("schemaVersion")
    if schema_version is not None and schema_version != SCHEMA_VERSION:
        errors.append(
            _err(path, "schemaVersion", f"unsupported schemaVersion {schema_version!r}; expected {SCHEMA_VERSION}")
        )

    template_id = data.get("id")
    if isinstance(template_id, str) and not TEMPLATE_ID_PATTERN.match(template_id):
        errors.append(
            _err(
                path,
                "id",
                "must be 3-64 chars of lowercase alphanumeric and hyphens, "
                "starting and ending with an alphanumeric",
            )
        )

    for field in ("name", "version", "publisher", "description"):
        value = data.get(field)
        if value is not None and (not isinstance(value, str) or not value.strip()):
            errors.append(_err(path, field, "must be a non-empty string"))

    category = data.get("category")
    if category is not None and category not in VALID_CATEGORIES:
        errors.append(
            _err(path, "category", f"must be one of {sorted(VALID_CATEGORIES)}; got {category!r}")
        )

    # --- Platforms ---
    platforms = data.get("platforms")
    if platforms is None:
        return errors
    if not isinstance(platforms, list):
        errors.append(_err(path, "platforms", "must be an array"))
        return errors
    if len(platforms) == 0:
        errors.append(_err(path, "platforms", "must contain at least one platform configuration"))
        return errors

    seen_platforms: set[str] = set()
    for index, platform_entry in enumerate(platforms):
        entry_path = f"{path} -> platforms[{index}]"
        errors.extend(_validate_platform(platform_entry, entry_path, seen_platforms))

    return errors


def _validate_platform(
    entry: object, path: str, seen_platforms: set[str]
) -> list[ValidationError]:
    errors: list[ValidationError] = []

    if not isinstance(entry, dict):
        return [_err(path, "<root>", "platform entry must be a JSON object")]

    for field in sorted(REQUIRED_PLATFORM_FIELDS - set(entry.keys())):
        errors.append(_err(path, field, "missing required field"))

    for field in sorted(set(entry.keys()) - REQUIRED_PLATFORM_FIELDS - OPTIONAL_PLATFORM_FIELDS):
        errors.append(_err(path, field, "unknown field"))

    # Platform value + uniqueness
    platform = entry.get("platform")
    if platform is not None:
        if platform not in VALID_PLATFORMS:
            errors.append(
                _err(path, "platform", f"must be one of {sorted(VALID_PLATFORMS)}; got {platform!r}")
            )
        elif platform in seen_platforms:
            errors.append(_err(path, "platform", f"duplicate platform {platform!r}"))
        else:
            seen_platforms.add(platform)

    # Source type and source-specific fields
    source_type = entry.get("sourceType")
    if source_type is not None and source_type not in VALID_SOURCE_TYPES:
        errors.append(
            _err(
                path,
                "sourceType",
                f"must be one of {sorted(VALID_SOURCE_TYPES)}; got {source_type!r}",
            )
        )

    object_id = entry.get("objectId")
    download_url = entry.get("downloadUrl")

    if source_type == "server":
        if not object_id:
            errors.append(_err(path, "objectId", "required when sourceType is 'server'"))
        if download_url:
            errors.append(_err(path, "downloadUrl", "must be omitted when sourceType is 'server'"))
    elif source_type == "url":
        if not download_url:
            errors.append(_err(path, "downloadUrl", "required when sourceType is 'url'"))
        if object_id:
            errors.append(_err(path, "objectId", "must be omitted when sourceType is 'url'"))
    elif source_type == "manual":
        if object_id:
            errors.append(_err(path, "objectId", "must be omitted when sourceType is 'manual'"))
        if download_url:
            errors.append(_err(path, "downloadUrl", "must be omitted when sourceType is 'manual'"))

    if download_url is not None:
        if not isinstance(download_url, str) or not HTTPS_URL_PATTERN.match(download_url):
            errors.append(_err(path, "downloadUrl", "must be a valid HTTPS URL"))

    # SHA-256 format
    sha256 = entry.get("sha256")
    if sha256 is not None:
        if not isinstance(sha256, str) or not SHA256_PATTERN.match(sha256):
            errors.append(_err(path, "sha256", "must be exactly 64 hexadecimal characters"))

    # Size
    size = entry.get("size")
    if size is not None:
        if not isinstance(size, int) or isinstance(size, bool) or size < 1:
            errors.append(_err(path, "size", "must be a positive integer (bytes)"))

    # Install command must contain {file} exactly once
    install_command = entry.get("installCommand")
    if install_command is not None:
        if not isinstance(install_command, str) or not install_command.strip():
            errors.append(_err(path, "installCommand", "must be a non-empty string"))
        else:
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

    # Install mode
    install_mode = entry.get("installMode")
    if install_mode is not None and install_mode not in VALID_INSTALL_MODES:
        errors.append(
            _err(
                path,
                "installMode",
                f"must be one of {sorted(VALID_INSTALL_MODES)}; got {install_mode!r}",
            )
        )

    # proton-prefix only makes sense on linux
    if install_mode == "proton-prefix" and platform is not None and platform != "linux":
        errors.append(
            _err(
                path,
                "installMode",
                "'proton-prefix' is only valid when platform is 'linux'",
            )
        )

    # Detection type
    detection_type = entry.get("detectionType")
    if detection_type is not None and detection_type not in VALID_DETECTION_TYPES:
        errors.append(
            _err(
                path,
                "detectionType",
                f"must be one of {sorted(VALID_DETECTION_TYPES)}; got {detection_type!r}",
            )
        )

    # Detection value
    detection_value = entry.get("detectionValue")
    if detection_value is not None:
        if not isinstance(detection_value, str) or not detection_value.strip():
            errors.append(_err(path, "detectionValue", "must be a non-empty string"))

    # registry detection only meaningful on windows
    if detection_type == "registry" and platform is not None and platform != "windows":
        errors.append(
            _err(
                path,
                "detectionType",
                "'registry' detection is only valid when platform is 'windows'",
            )
        )

    # proton-file detection only meaningful on linux
    if detection_type == "proton-file" and platform is not None and platform != "linux":
        errors.append(
            _err(
                path,
                "detectionType",
                "'proton-file' detection is only valid when platform is 'linux'",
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
            print(f"OK  {schema_path} (valid JSON)")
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
