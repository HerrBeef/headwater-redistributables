#!/usr/bin/env python3
"""Validate templates against the JSON Schema using the reference jsonschema library.

This script is used in CI to catch drift between schema/template.schema.json
and the dependency-free custom validator (tools/validate.py). It requires the
third-party `jsonschema` package (pip install jsonschema rfc3986-validator),
which is intentionally NOT a dependency of the custom validator — that remains
stdlib-only for local use. The rfc3986-validator package registers the URI
format checker needed for format: uri assertions.

Usage:
    pip install jsonschema rfc3986-validator
    python3 tools/validate_schema.py [template.json ...]
    python3 tools/validate_schema.py --all
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

try:
    from jsonschema import Draft202012Validator, FormatChecker
except ImportError:
    print("error: jsonschema package required. Install with: pip install jsonschema rfc3986-validator", file=sys.stderr)
    sys.exit(2)


def main(argv: list[str]) -> int:
    repo_root = Path(__file__).resolve().parent.parent
    schema_path = repo_root / "schema" / "template.schema.json"
    templates_dir = repo_root / "templates"

    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    print(f"OK  {schema_path} (valid Draft 2020-12 schema, format checking enabled)")

    args = [a for a in argv[1:] if a != "--all"]
    if "--all" in argv or not args:
        files = sorted(templates_dir.glob("*.json"))
    else:
        files = [Path(a) for a in args]

    if not files:
        print("no template files found", file=sys.stderr)
        return 1

    failed = False
    for file_path in files:
        try:
            data = json.loads(file_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"FAIL {file_path}: cannot parse: {exc}", file=sys.stderr)
            failed = True
            continue
        errors = sorted(validator.iter_errors(data), key=lambda e: list(e.path))
        if errors:
            failed = True
            for error in errors:
                location = "/".join(str(p) for p in error.absolute_path) or "<root>"
                print(f"FAIL {file_path}: {location}: {error.message}", file=sys.stderr)
        else:
            print(f"OK   {file_path}")

    if failed:
        return 1
    print(f"\nAll {len(files)} template(s) conform to the JSON Schema.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
