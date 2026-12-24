#!/usr/bin/env python3
"""Parity tests: custom validator and JSON Schema must agree on every case.

Run with: pip install jsonschema rfc3986-validator && python3 tools/test_schema_parity.py

These tests catch drift between tools/validate.py (stdlib-only, used locally)
and schema/template.schema.json (formal specification, validated in CI with
the reference jsonschema library). Every case is checked in both directions:
if one validator accepts, the other must accept; if one rejects, the other
must reject.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from validate import validate_template  # noqa: E402

try:
    from jsonschema import Draft202012Validator, FormatChecker
except ImportError:
    print("error: jsonschema required. Install with: pip install jsonschema rfc3986-validator", file=sys.stderr)
    sys.exit(2)

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = REPO_ROOT / "schema" / "template.schema.json"
FIXTURES_DIR = REPO_ROOT / "tools" / "fixtures"
TEMPLATES_DIR = REPO_ROOT / "templates"


def make_base() -> dict:
    return {
        "schemaVersion": 1,
        "id": "test-runtime",
        "name": "Test Runtime",
        "version": "1.0.0",
        "publisher": "Test Publisher",
        "description": "A test redistributable runtime.",
        "category": "runtime",
        "platforms": [
            {
                "platform": "windows",
                "sourceType": "manual",
                "installCommand": '"{file}" /quiet',
                "installMode": "native",
                "detectionType": "file",
                "detectionValue": "C:\\Windows\\System32\\test.dll",
            }
        ],
    }


def clone(template: dict) -> dict:
    return json.loads(json.dumps(template))


def make_v2_base(package_format: str = "tar") -> dict:
    """A valid schema v2 template with a built-in native Linux package."""
    return {
        "schemaVersion": 2,
        "id": "test-native-runtime",
        "name": "Test Native Runtime",
        "version": "1.0.0",
        "publisher": "Test Publisher",
        "description": "A test native Linux redistributable runtime.",
        "category": "runtime",
        "platforms": [
            {
                "platform": "linux",
                "hostPlatform": "linux",
                "sourceType": "url",
                "downloadUrl": f"https://example.com/runtime.{package_format}",
                "sha256": "a" * 64,
                "size": 12345,
                "installMode": "native",
                "packageFormat": package_format,
                "detectionType": "file",
                "detectionValue": "{redist_dir}/usr/lib/libruntime.so",
            }
        ],
    }


class TestSchemaParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(cls.schema)
        cls.validator = Draft202012Validator(cls.schema, format_checker=FormatChecker())

    def assert_parity(self, name: str, data: object, expected_valid: bool) -> None:
        custom_errors = validate_template(data, name)
        custom_valid = len(custom_errors) == 0
        schema_errors = list(self.validator.iter_errors(data))
        schema_valid = len(schema_errors) == 0

        self.assertEqual(
            custom_valid,
            schema_valid,
            f"{name}: custom={'valid' if custom_valid else 'invalid'} "
            f"but schema={'valid' if schema_valid else 'invalid'}. "
            f"custom errors: {[str(e) for e in custom_errors]}, "
            f"schema errors: {[e.message for e in schema_errors]}",
        )
        self.assertEqual(
            custom_valid,
            expected_valid,
            f"{name}: expected {'valid' if expected_valid else 'invalid'}, "
            f"got {'valid' if custom_valid else 'invalid'}",
        )

    # --- Valid cases: both must accept ---

    def test_valid_base(self) -> None:
        self.assert_parity("valid base", make_base(), True)

    def test_valid_with_all_optionals(self) -> None:
        t = make_base()
        t["notes"] = "Some notes."
        t["platforms"][0]["hostPlatform"] = "windows"
        t["platforms"][0]["sha256"] = "a" * 64
        t["platforms"][0]["size"] = 12345
        self.assert_parity("valid with optionals", t, True)

    def test_valid_url_source(self) -> None:
        t = make_base()
        t["platforms"][0]["sourceType"] = "url"
        t["platforms"][0]["downloadUrl"] = "https://example.com/installer.exe"
        self.assert_parity("valid url source", t, True)

    def test_valid_server_source(self) -> None:
        t = make_base()
        t["platforms"][0]["sourceType"] = "server"
        t["platforms"][0]["objectId"] = "abc-123"
        self.assert_parity("valid server source", t, True)

    def test_valid_proton_config(self) -> None:
        t = make_base()
        t["platforms"][0]["hostPlatform"] = "linux"
        t["platforms"][0]["installMode"] = "proton-prefix"
        t["platforms"][0]["detectionType"] = "proton-file"
        t["platforms"][0]["detectionValue"] = "C:\\windows\\system32\\test.dll"
        self.assert_parity("valid proton config", t, True)

    def test_valid_linux_native(self) -> None:
        t = make_base()
        t["platforms"][0]["platform"] = "linux"
        t["platforms"][0]["detectionValue"] = "/usr/lib/test.so"
        self.assert_parity("valid linux native", t, True)

    def test_valid_registry_detection(self) -> None:
        t = make_base()
        t["platforms"][0]["detectionType"] = "registry"
        t["platforms"][0]["detectionValue"] = "HKLM\\SOFTWARE\\Test"
        self.assert_parity("valid registry detection", t, True)

    def test_valid_same_target_two_hosts(self) -> None:
        t = make_base()
        t["platforms"] = [
            {
                "platform": "windows",
                "hostPlatform": "windows",
                "sourceType": "manual",
                "installCommand": '"{file}" /q',
                "installMode": "native",
                "detectionType": "registry",
                "detectionValue": "HKLM\\SOFTWARE\\Test",
            },
            {
                "platform": "windows",
                "hostPlatform": "linux",
                "sourceType": "manual",
                "installCommand": '"{file}" /q',
                "installMode": "proton-prefix",
                "detectionType": "proton-file",
                "detectionValue": "C:\\windows\\system32\\test.dll",
            },
        ]
        self.assert_parity("valid same target two hosts", t, True)

    # --- Schema v2 valid cases: both must accept ---

    def test_valid_v2_tar(self) -> None:
        self.assert_parity("v2 tar", make_v2_base("tar"), True)

    def test_valid_v2_deb(self) -> None:
        self.assert_parity("v2 deb", make_v2_base("deb"), True)

    def test_valid_v2_rpm(self) -> None:
        self.assert_parity("v2 rpm", make_v2_base("rpm"), True)

    def test_valid_v2_appimage(self) -> None:
        self.assert_parity("v2 appimage", make_v2_base("appimage"), True)

    def test_valid_v2_without_host_platform(self) -> None:
        t = make_v2_base("tar")
        del t["platforms"][0]["hostPlatform"]
        self.assert_parity("v2 without hostPlatform", t, True)

    def test_valid_v2_command_detection(self) -> None:
        t = make_v2_base("tar")
        t["platforms"][0]["detectionType"] = "command"
        t["platforms"][0]["detectionValue"] = "{redist_dir}/bin/tool --version"
        self.assert_parity("v2 command detection", t, True)

    def test_valid_v2_server_source(self) -> None:
        t = make_v2_base("tar")
        t["platforms"][0]["sourceType"] = "server"
        t["platforms"][0]["objectId"] = "abc-123"
        del t["platforms"][0]["downloadUrl"]
        self.assert_parity("v2 server source", t, True)

    def test_valid_v2_empty_install_command(self) -> None:
        t = make_v2_base("tar")
        t["platforms"][0]["installCommand"] = ""
        self.assert_parity("v2 empty installCommand", t, True)

    def test_valid_v2_custom_command_without_package_format(self) -> None:
        t = make_v2_base("tar")
        del t["platforms"][0]["packageFormat"]
        t["platforms"][0]["installCommand"] = '"{file}" --silent'
        self.assert_parity("v2 custom command", t, True)

    # --- Schema v2 invalid cases: both must reject ---

    def test_invalid_v2_package_format_on_v1(self) -> None:
        t = make_v2_base("tar")
        t["schemaVersion"] = 1
        self.assert_parity("v1 with packageFormat", t, False)

    def test_invalid_v2_windows_target(self) -> None:
        t = make_v2_base("tar")
        t["platforms"][0]["platform"] = "windows"
        t["platforms"][0]["hostPlatform"] = "windows"
        self.assert_parity("v2 windows target", t, False)

    def test_invalid_v2_windows_host(self) -> None:
        t = make_v2_base("tar")
        t["platforms"][0]["hostPlatform"] = "windows"
        self.assert_parity("v2 windows host", t, False)

    def test_invalid_v2_proton_prefix_mode(self) -> None:
        t = make_v2_base("tar")
        t["platforms"][0]["installMode"] = "proton-prefix"
        self.assert_parity("v2 proton-prefix mode", t, False)

    def test_invalid_v2_manual_source(self) -> None:
        t = make_v2_base("tar")
        t["platforms"][0]["sourceType"] = "manual"
        del t["platforms"][0]["downloadUrl"]
        self.assert_parity("v2 manual source", t, False)

    def test_invalid_v2_missing_sha256(self) -> None:
        t = make_v2_base("tar")
        del t["platforms"][0]["sha256"]
        self.assert_parity("v2 missing sha256", t, False)

    def test_invalid_v2_non_empty_install_command(self) -> None:
        t = make_v2_base("tar")
        t["platforms"][0]["installCommand"] = "tar -xf {file}"
        self.assert_parity("v2 non-empty installCommand", t, False)

    def test_invalid_v2_registry_detection(self) -> None:
        t = make_v2_base("tar")
        t["platforms"][0]["detectionType"] = "registry"
        self.assert_parity("v2 registry detection", t, False)

    def test_invalid_v2_proton_file_detection(self) -> None:
        t = make_v2_base("tar")
        t["platforms"][0]["detectionType"] = "proton-file"
        self.assert_parity("v2 proton-file detection", t, False)

    def test_invalid_v2_bad_package_format_value(self) -> None:
        t = make_v2_base("tar")
        t["platforms"][0]["packageFormat"] = "zip"
        self.assert_parity("v2 bad packageFormat value", t, False)

    def test_invalid_v2_package_format_null(self) -> None:
        t = make_v2_base("tar")
        t["platforms"][0]["packageFormat"] = None
        self.assert_parity("v2 packageFormat=null", t, False)

    def test_invalid_v1_missing_install_command(self) -> None:
        t = make_base()
        del t["platforms"][0]["installCommand"]
        self.assert_parity("v1 missing installCommand", t, False)

    # --- Invalid cases: both must reject ---

    def test_invalid_url_without_download_url(self) -> None:
        t = make_base()
        t["platforms"][0]["sourceType"] = "url"
        self.assert_parity("url without downloadUrl", t, False)

    def test_invalid_url_with_object_id(self) -> None:
        t = make_base()
        t["platforms"][0]["sourceType"] = "url"
        t["platforms"][0]["downloadUrl"] = "https://example.com/a.exe"
        t["platforms"][0]["objectId"] = "abc"
        self.assert_parity("url with objectId", t, False)

    def test_invalid_server_without_object_id(self) -> None:
        t = make_base()
        t["platforms"][0]["sourceType"] = "server"
        self.assert_parity("server without objectId", t, False)

    def test_invalid_server_with_download_url(self) -> None:
        t = make_base()
        t["platforms"][0]["sourceType"] = "server"
        t["platforms"][0]["objectId"] = "abc"
        t["platforms"][0]["downloadUrl"] = "https://example.com/a.exe"
        self.assert_parity("server with downloadUrl", t, False)

    def test_invalid_manual_with_object_id(self) -> None:
        t = make_base()
        t["platforms"][0]["objectId"] = "abc"
        self.assert_parity("manual with objectId", t, False)

    def test_invalid_manual_with_download_url(self) -> None:
        t = make_base()
        t["platforms"][0]["downloadUrl"] = "https://example.com/a.exe"
        self.assert_parity("manual with downloadUrl", t, False)

    def test_invalid_proton_prefix_implicit_windows_host(self) -> None:
        t = make_base()
        t["platforms"][0]["installMode"] = "proton-prefix"
        self.assert_parity("proton-prefix implicit windows host", t, False)

    def test_invalid_proton_prefix_explicit_windows_host(self) -> None:
        t = make_base()
        t["platforms"][0]["hostPlatform"] = "windows"
        t["platforms"][0]["installMode"] = "proton-prefix"
        self.assert_parity("proton-prefix explicit windows host", t, False)

    def test_invalid_registry_on_linux_host(self) -> None:
        t = make_base()
        t["platforms"][0]["hostPlatform"] = "linux"
        t["platforms"][0]["detectionType"] = "registry"
        self.assert_parity("registry on linux host", t, False)

    def test_invalid_proton_file_on_windows_host(self) -> None:
        t = make_base()
        t["platforms"][0]["detectionType"] = "proton-file"
        self.assert_parity("proton-file on windows host", t, False)

    def test_invalid_notes_null(self) -> None:
        t = make_base()
        t["notes"] = None
        self.assert_parity("notes=null", t, False)

    def test_invalid_host_platform_null(self) -> None:
        t = make_base()
        t["platforms"][0]["hostPlatform"] = None
        self.assert_parity("hostPlatform=null", t, False)

    def test_invalid_sha256_null(self) -> None:
        t = make_base()
        t["platforms"][0]["sha256"] = None
        self.assert_parity("sha256=null", t, False)

    def test_invalid_size_null(self) -> None:
        t = make_base()
        t["platforms"][0]["size"] = None
        self.assert_parity("size=null", t, False)

    def test_invalid_object_id_empty(self) -> None:
        t = make_base()
        t["platforms"][0]["sourceType"] = "server"
        t["platforms"][0]["objectId"] = ""
        self.assert_parity("objectId empty string", t, False)

    def test_invalid_object_id_null(self) -> None:
        t = make_base()
        t["platforms"][0]["sourceType"] = "server"
        t["platforms"][0]["objectId"] = None
        self.assert_parity("objectId=null", t, False)

    def test_invalid_download_url_null(self) -> None:
        t = make_base()
        t["platforms"][0]["sourceType"] = "url"
        t["platforms"][0]["downloadUrl"] = None
        self.assert_parity("downloadUrl=null", t, False)

    def test_invalid_download_url_http(self) -> None:
        t = make_base()
        t["platforms"][0]["sourceType"] = "url"
        t["platforms"][0]["downloadUrl"] = "http://insecure.example.com/a.exe"
        self.assert_parity("downloadUrl http", t, False)

    def test_invalid_sha256_format(self) -> None:
        t = make_base()
        t["platforms"][0]["sha256"] = "not-a-valid-hash"
        self.assert_parity("sha256 bad format", t, False)

    def test_invalid_size_zero(self) -> None:
        t = make_base()
        t["platforms"][0]["size"] = 0
        self.assert_parity("size=0", t, False)

    def test_invalid_size_negative(self) -> None:
        t = make_base()
        t["platforms"][0]["size"] = -1
        self.assert_parity("size=-1", t, False)

    def test_invalid_name_too_long(self) -> None:
        t = make_base()
        t["name"] = "A" * 201
        self.assert_parity("name 201 chars", t, False)

    def test_invalid_description_too_long(self) -> None:
        t = make_base()
        t["description"] = "A" * 2001
        self.assert_parity("description 2001 chars", t, False)

    def test_invalid_id_pattern(self) -> None:
        t = make_base()
        t["id"] = "INVALID_ID"
        self.assert_parity("id bad pattern", t, False)

    def test_invalid_schema_version(self) -> None:
        t = make_base()
        t["schemaVersion"] = 3
        self.assert_parity("schemaVersion=3", t, False)

    def test_invalid_category(self) -> None:
        t = make_base()
        t["category"] = "bogus"
        self.assert_parity("category bogus", t, False)

    def test_invalid_platform_value(self) -> None:
        t = make_base()
        t["platforms"][0]["platform"] = "freebsd"
        self.assert_parity("platform freebsd", t, False)

    def test_invalid_host_platform_value(self) -> None:
        t = make_base()
        t["platforms"][0]["hostPlatform"] = "freebsd"
        self.assert_parity("hostPlatform freebsd", t, False)

    def test_invalid_source_type(self) -> None:
        t = make_base()
        t["platforms"][0]["sourceType"] = "ftp"
        self.assert_parity("sourceType ftp", t, False)

    def test_invalid_install_mode(self) -> None:
        t = make_base()
        t["platforms"][0]["installMode"] = "wine"
        self.assert_parity("installMode wine", t, False)

    def test_invalid_detection_type(self) -> None:
        t = make_base()
        t["platforms"][0]["detectionType"] = "magic"
        self.assert_parity("detectionType magic", t, False)

    def test_invalid_missing_file_placeholder(self) -> None:
        # Schema pattern requires {file}; custom validator requires exactly once.
        t = make_base()
        t["platforms"][0]["installCommand"] = "installer.exe /quiet"
        self.assert_parity("missing {file} placeholder", t, False)

    def test_invalid_unknown_top_level_field(self) -> None:
        t = make_base()
        t["bogus"] = True
        self.assert_parity("unknown top-level field", t, False)

    def test_invalid_unknown_platform_field(self) -> None:
        t = make_base()
        t["platforms"][0]["bogus"] = 1
        self.assert_parity("unknown platform field", t, False)

    def test_invalid_empty_platforms(self) -> None:
        t = make_base()
        t["platforms"] = []
        self.assert_parity("empty platforms", t, False)

    def test_invalid_empty_detection_value(self) -> None:
        t = make_base()
        t["platforms"][0]["detectionValue"] = ""
        self.assert_parity("empty detectionValue", t, False)

    # --- Regression tests for parity gaps found in review ---

    def test_invalid_whitespace_only_name(self) -> None:
        t = make_base()
        t["name"] = "   "
        self.assert_parity("whitespace-only name", t, False)

    def test_invalid_whitespace_only_version(self) -> None:
        t = make_base()
        t["version"] = "  "
        self.assert_parity("whitespace-only version", t, False)

    def test_invalid_whitespace_only_publisher(self) -> None:
        t = make_base()
        t["publisher"] = "\t"
        self.assert_parity("whitespace-only publisher", t, False)

    def test_invalid_whitespace_only_description(self) -> None:
        t = make_base()
        t["description"] = "   "
        self.assert_parity("whitespace-only description", t, False)

    def test_invalid_whitespace_only_detection_value(self) -> None:
        t = make_base()
        t["platforms"][0]["detectionValue"] = "   "
        self.assert_parity("whitespace-only detectionValue", t, False)

    def test_integral_float_schema_version(self) -> None:
        """JSON Schema draft 2020-12 treats 1.0 as an integer; both must accept."""
        t = make_base()
        t["schemaVersion"] = 1.0
        self.assert_parity("schemaVersion=1.0 (integral float)", t, True)

    def test_integral_float_size(self) -> None:
        """JSON Schema draft 2020-12 treats 1.0 as an integer; both must accept."""
        t = make_base()
        t["platforms"][0]["size"] = 100.0
        self.assert_parity("size=100.0 (integral float)", t, True)

    def test_non_integral_float_schema_version(self) -> None:
        t = make_base()
        t["schemaVersion"] = 1.5
        self.assert_parity("schemaVersion=1.5 (non-integral)", t, False)

    def test_non_integral_float_size(self) -> None:
        t = make_base()
        t["platforms"][0]["size"] = 1.5
        self.assert_parity("size=1.5 (non-integral)", t, False)

    def test_invalid_uppercase_https_url(self) -> None:
        """URL scheme matching is case-sensitive (lowercase https:// only)."""
        t = make_base()
        t["platforms"][0]["sourceType"] = "url"
        t["platforms"][0]["downloadUrl"] = "HTTPS://example.com/a.exe"
        self.assert_parity("uppercase HTTPS://", t, False)

    def test_invalid_url_with_spaces(self) -> None:
        t = make_base()
        t["platforms"][0]["sourceType"] = "url"
        t["platforms"][0]["downloadUrl"] = "https://example.com/a b.exe"
        self.assert_parity("URL with spaces", t, False)

    def test_invalid_url_empty_domain(self) -> None:
        t = make_base()
        t["platforms"][0]["sourceType"] = "url"
        t["platforms"][0]["downloadUrl"] = "https://"
        self.assert_parity("https:// empty domain", t, False)

    def test_invalid_multiline_install_command(self) -> None:
        """Install commands must not contain newlines (schema `.` doesn't match \\n)."""
        t = make_base()
        t["platforms"][0]["installCommand"] = '"{file}"\n/quiet'
        self.assert_parity("multiline installCommand", t, False)

    # --- Trailing newline / carriage return regression tests ---
    # Python's $ regex anchor matches before a trailing \n, and . matches \r.
    # Both validators use \A...\Z absolute anchors and [^\r\n] to prevent this.

    def test_invalid_install_command_trailing_lf(self) -> None:
        t = make_base()
        t["platforms"][0]["installCommand"] = '"{file}"\n'
        self.assert_parity("installCommand trailing LF", t, False)

    def test_invalid_install_command_embedded_cr(self) -> None:
        t = make_base()
        t["platforms"][0]["installCommand"] = '"{file}"\r/quiet'
        self.assert_parity("installCommand embedded CR", t, False)

    def test_invalid_install_command_trailing_crlf(self) -> None:
        t = make_base()
        t["platforms"][0]["installCommand"] = '"{file}"\r\n'
        self.assert_parity("installCommand trailing CRLF", t, False)

    def test_invalid_id_trailing_lf(self) -> None:
        t = make_base()
        t["id"] = "test-runtime\n"
        self.assert_parity("id trailing LF", t, False)

    def test_invalid_id_trailing_cr(self) -> None:
        t = make_base()
        t["id"] = "test-runtime\r"
        self.assert_parity("id trailing CR", t, False)

    def test_invalid_sha256_trailing_lf(self) -> None:
        t = make_base()
        t["platforms"][0]["sha256"] = "a" * 64 + "\n"
        self.assert_parity("sha256 trailing LF", t, False)

    def test_invalid_download_url_trailing_lf(self) -> None:
        t = make_base()
        t["platforms"][0]["sourceType"] = "url"
        t["platforms"][0]["downloadUrl"] = "https://example.com/a.exe\n"
        self.assert_parity("downloadUrl trailing LF", t, False)

    def test_invalid_download_url_trailing_cr(self) -> None:
        t = make_base()
        t["platforms"][0]["sourceType"] = "url"
        t["platforms"][0]["downloadUrl"] = "https://example.com/a.exe\r"
        self.assert_parity("downloadUrl trailing CR", t, False)

    # --- URI format checker availability ---

    def test_uri_format_checker_available(self) -> None:
        """CI must install rfc3986-validator so format: uri is actually asserted.

        Without this package, FormatChecker has no 'uri' entry and the
        schema's format keyword is silently ignored.
        """
        from jsonschema import FormatChecker

        checker = FormatChecker()
        self.assertIn(
            "uri",
            checker.checkers,
            "URI format checker not available. Install rfc3986-validator: "
            "pip install rfc3986-validator",
        )

    def test_uri_format_rejects_invalid_percent_encoding(self) -> None:
        """The schema's format: uri (with rfc3986-validator) rejects bad % encoding.

        NOTE: The custom stdlib validator uses regex-only URL validation and
        does NOT replicate RFC 3986 percent-encoding checks. This is a
        documented parity gap — the schema is stricter here. This test only
        asserts the schema side; the custom side is expected to accept.
        """
        t = make_base()
        t["platforms"][0]["sourceType"] = "url"
        t["platforms"][0]["downloadUrl"] = "https://example.com/%zz"
        schema_errors = list(self.validator.iter_errors(t))
        self.assertTrue(
            schema_errors,
            "schema should reject invalid percent-encoding via format: uri",
        )

    # --- Cross-implementation regex compatibility ---

    def test_schema_patterns_screened_for_python_specific_syntax(self) -> None:
        """Screen schema patterns for known Python-specific regex constructs.

        This is a blacklist screen, not a full ECMA-262 compatibility check.
        The authoritative ECMA-262 validation is tools/check_ecma262_patterns.js,
        which compiles every pattern with Node's RegExp in Unicode mode (run
        in CI). This Python test catches common Python-only constructs
        (\\A, \\Z, (?P<name>...) without requiring Node.js for local development.
        """
        import re as _re

        PYTHON_ONLY_CONSTRUCTS = [
            ("\\A", "absolute start anchor (use ^)"),
            ("\\Z", "absolute end anchor (use $ + not clause for CR/LF)"),
            ("(?P<", "named group syntax"),
            ("(?P=", "named group backreference"),
            ("\\b{", "Python 3.12+ word boundary with braces"),
        ]

        def find_patterns(obj: object, path: str = "") -> list[tuple[str, str]]:
            results: list[tuple[str, str]] = []
            if isinstance(obj, dict):
                for k, v in obj.items():
                    if k == "pattern" and isinstance(v, str):
                        results.append((path, v))
                    else:
                        results.extend(find_patterns(v, f"{path}.{k}"))
            elif isinstance(obj, list):
                for i, item in enumerate(obj):
                    results.extend(find_patterns(item, f"{path}[{i}]"))
            return results

        failures: list[str] = []
        for path, pattern in find_patterns(self.schema):
            for construct, description in PYTHON_ONLY_CONSTRUCTS:
                if construct in pattern:
                    failures.append(
                        f"{path}: contains {construct!r} ({description}): {pattern!r}"
                    )
            # Also verify the pattern compiles in Python (sanity check)
            try:
                _re.compile(pattern)
            except _re.error as exc:
                failures.append(f"{path}: pattern does not compile: {exc}")

        self.assertEqual(
            failures,
            [],
            "Schema contains Python-specific regex syntax that breaks "
            "ECMA-262 consumers:\n" + "\n".join(failures),
        )

    # --- Fixture parity: every fixture must agree between both validators ---
    #
    # Known gaps where JSON Schema cannot express a rule the custom validator
    # enforces (documented in README "Validator parity" section):
    #   - Duplicate (platform, hostPlatform) detection: cross-item uniqueness
    #     on a computed key is not expressible in Draft 2020-12.
    #   - Unique template IDs across files: cross-file check, out of scope for
    #     a single-document schema.
    # Fixtures covering only these rules are verified against the custom
    # validator alone.

    CUSTOM_ONLY_FIXTURES = {"duplicate-platform.json"}

    def test_fixture_parity(self) -> None:
        for category, expected_valid in (("valid", True), ("invalid", False)):
            fixture_dir = FIXTURES_DIR / category
            for fixture in sorted(fixture_dir.glob("*.json")):
                with self.subTest(fixture=f"{category}/{fixture.name}"):
                    data = json.loads(fixture.read_text(encoding="utf-8"))
                    if fixture.name in self.CUSTOM_ONLY_FIXTURES:
                        custom_errors = validate_template(data, fixture.name)
                        self.assertEqual(
                            len(custom_errors) == 0,
                            expected_valid,
                            f"{fixture.name}: custom validator mismatch",
                        )
                        continue
                    self.assert_parity(f"fixture {category}/{fixture.name}", data, expected_valid)

    def test_seed_template_parity(self) -> None:
        for template in sorted(TEMPLATES_DIR.glob("*.json")):
            with self.subTest(template=template.name):
                data = json.loads(template.read_text(encoding="utf-8"))
                self.assert_parity(f"seed {template.name}", data, True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
