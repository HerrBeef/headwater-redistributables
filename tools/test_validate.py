#!/usr/bin/env python3
"""Tests for tools/validate.py. Run with: python3 tools/test_validate.py"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from validate import validate_template, validate_unique_ids  # noqa: E402

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def make_valid_template() -> dict:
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
                "sourceType": "url",
                "downloadUrl": "https://example.com/installer.exe",
                "sha256": "a" * 64,
                "size": 12345,
                "installCommand": '"{file}" /quiet /norestart',
                "installMode": "native",
                "detectionType": "file",
                "detectionValue": "C:\\Windows\\System32\\test.dll",
            }
        ],
    }


def field_errors(errors: list) -> set[str]:
    return {e.field for e in errors}


class TestValidTemplate(unittest.TestCase):
    def test_minimal_valid_template(self) -> None:
        errors = validate_template(make_valid_template(), "test")
        self.assertEqual(errors, [], f"unexpected errors: {errors}")

    def test_valid_with_all_optional_fields(self) -> None:
        template = make_valid_template()
        template["notes"] = "Some reviewer notes."
        template["platforms"][0]["hostPlatform"] = "windows"
        errors = validate_template(template, "test")
        self.assertEqual(errors, [], f"unexpected errors: {errors}")

    def test_valid_manual_source(self) -> None:
        template = make_valid_template()
        template["platforms"][0] = {
            "platform": "windows",
            "sourceType": "manual",
            "installCommand": '"{file}" /quiet',
            "installMode": "native",
            "detectionType": "registry",
            "detectionValue": "HKLM\\SOFTWARE\\Test",
        }
        errors = validate_template(template, "test")
        self.assertEqual(errors, [], f"unexpected errors: {errors}")

    def test_valid_server_source(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["sourceType"] = "server"
        template["platforms"][0]["objectId"] = "abc-123"
        del template["platforms"][0]["downloadUrl"]
        errors = validate_template(template, "test")
        self.assertEqual(errors, [], f"unexpected errors: {errors}")

    def test_valid_linux_proton(self) -> None:
        template = make_valid_template()
        template["platforms"] = [
            {
                "platform": "windows",
                "hostPlatform": "linux",
                "sourceType": "url",
                "downloadUrl": "https://example.com/installer.exe",
                "installCommand": '"{file}" /quiet /norestart',
                "installMode": "proton-prefix",
                "detectionType": "proton-file",
                "detectionValue": "C:\\windows\\system32\\test.dll",
            }
        ]
        errors = validate_template(template, "test")
        self.assertEqual(errors, [], f"unexpected errors: {errors}")

    def test_valid_same_target_different_hosts(self) -> None:
        """Same game target platform with different hostPlatform values is valid."""
        template = make_valid_template()
        template["platforms"] = [
            {
                "platform": "windows",
                "hostPlatform": "windows",
                "sourceType": "url",
                "downloadUrl": "https://example.com/installer.exe",
                "installCommand": '"{file}" /quiet',
                "installMode": "native",
                "detectionType": "registry",
                "detectionValue": "HKLM\\SOFTWARE\\Test",
            },
            {
                "platform": "windows",
                "hostPlatform": "linux",
                "sourceType": "url",
                "downloadUrl": "https://example.com/installer.exe",
                "installCommand": '"{file}" /quiet',
                "installMode": "proton-prefix",
                "detectionType": "proton-file",
                "detectionValue": "C:\\windows\\system32\\test.dll",
            },
        ]
        errors = validate_template(template, "test")
        self.assertEqual(errors, [], f"unexpected errors: {errors}")

    def test_valid_host_platform_defaults_to_platform(self) -> None:
        """Omitting hostPlatform means the host equals the target platform."""
        template = make_valid_template()
        template["platforms"] = [
            {
                "platform": "linux",
                "sourceType": "url",
                "downloadUrl": "https://example.com/installer",
                "installCommand": '"{file}" --silent',
                "installMode": "native",
                "detectionType": "file",
                "detectionValue": "/usr/lib/test.so",
            }
        ]
        errors = validate_template(template, "test")
        self.assertEqual(errors, [], f"unexpected errors: {errors}")


class TestTypeChecking(unittest.TestCase):
    """Type and null safety: wrong types must be rejected, never crash."""

    def test_null_top_level_fields_rejected(self) -> None:
        template = {k: None for k in make_valid_template()}
        errors = validate_template(template, "test")
        self.assertTrue(errors, "null top-level fields should be rejected")
        fields = field_errors(errors)
        for expected in ("schemaVersion", "id", "name", "category", "platforms"):
            self.assertIn(expected, fields)

    def test_null_platform_fields_rejected(self) -> None:
        template = make_valid_template()
        template["platforms"] = [
            {
                "platform": None,
                "sourceType": None,
                "installCommand": None,
                "installMode": None,
                "detectionType": None,
                "detectionValue": None,
            }
        ]
        errors = validate_template(template, "test")
        self.assertTrue(errors, "null platform fields should be rejected")
        fields = field_errors(errors)
        for expected in (
            "platform",
            "sourceType",
            "installCommand",
            "installMode",
            "detectionType",
            "detectionValue",
        ):
            self.assertIn(expected, fields)

    def test_numeric_id_rejected(self) -> None:
        template = make_valid_template()
        template["id"] = 12345
        errors = validate_template(template, "test")
        self.assertIn("id", field_errors(errors))

    def test_boolean_schema_version_rejected(self) -> None:
        """Python: True == 1, so bool must be explicitly excluded from int checks."""
        template = make_valid_template()
        template["schemaVersion"] = True
        errors = validate_template(template, "test")
        self.assertIn("schemaVersion", field_errors(errors))

    def test_integral_float_schema_version_accepted(self) -> None:
        """JSON Schema draft 2020-12 treats 1.0 as an integer; custom validator matches."""
        template = make_valid_template()
        template["schemaVersion"] = 1.0
        errors = validate_template(template, "test")
        self.assertEqual(errors, [], f"integral float should be accepted: {errors}")

    def test_non_integral_float_schema_version_rejected(self) -> None:
        template = make_valid_template()
        template["schemaVersion"] = 1.5
        errors = validate_template(template, "test")
        self.assertIn("schemaVersion", field_errors(errors))

    def test_integral_float_size_accepted(self) -> None:
        """JSON Schema draft 2020-12 treats integral floats as integers."""
        template = make_valid_template()
        template["platforms"][0]["size"] = 100.0
        errors = validate_template(template, "test")
        self.assertEqual(errors, [], f"integral float size should be accepted: {errors}")

    def test_non_integral_float_size_rejected(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["size"] = 1.5
        errors = validate_template(template, "test")
        self.assertIn("size", field_errors(errors))

    def test_string_schema_version_rejected(self) -> None:
        template = make_valid_template()
        template["schemaVersion"] = "1"
        errors = validate_template(template, "test")
        self.assertIn("schemaVersion", field_errors(errors))

    def test_list_enum_values_rejected_without_crash(self) -> None:
        """Enum fields given lists must produce errors, not TypeError."""
        for field, value in (
            ("category", ["runtime"]),
            ("platform", ["windows"]),
            ("sourceType", ["url"]),
            ("installMode", ["native"]),
            ("detectionType", ["file"]),
            ("hostPlatform", ["linux"]),
        ):
            with self.subTest(field=field):
                template = make_valid_template()
                if field == "category":
                    template["category"] = value
                else:
                    template["platforms"][0][field] = value
                try:
                    errors = validate_template(template, "test")
                except TypeError as exc:
                    self.fail(f"validator crashed on list {field}: {exc}")
                self.assertIn(field, field_errors(errors))

    def test_dict_enum_values_rejected_without_crash(self) -> None:
        template = make_valid_template()
        template["category"] = {"nested": "runtime"}
        try:
            errors = validate_template(template, "test")
        except TypeError as exc:
            self.fail(f"validator crashed on dict category: {exc}")
        self.assertIn("category", field_errors(errors))

    def test_boolean_size_rejected(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["size"] = True
        errors = validate_template(template, "test")
        self.assertIn("size", field_errors(errors))

    def test_string_size_rejected(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["size"] = "large"
        errors = validate_template(template, "test")
        self.assertIn("size", field_errors(errors))

    def test_float_size_rejected(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["size"] = 1.5
        errors = validate_template(template, "test")
        self.assertIn("size", field_errors(errors))

    def test_numeric_sha256_rejected(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["sha256"] = 12345
        errors = validate_template(template, "test")
        self.assertIn("sha256", field_errors(errors))

    def test_numeric_download_url_rejected(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["downloadUrl"] = 42
        errors = validate_template(template, "test")
        self.assertIn("downloadUrl", field_errors(errors))

    def test_numeric_object_id_rejected(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["sourceType"] = "server"
        template["platforms"][0]["objectId"] = 123
        del template["platforms"][0]["downloadUrl"]
        errors = validate_template(template, "test")
        self.assertIn("objectId", field_errors(errors))

    def test_platforms_not_array_rejected(self) -> None:
        template = make_valid_template()
        template["platforms"] = "not-an-array"
        errors = validate_template(template, "test")
        self.assertIn("platforms", field_errors(errors))

    def test_platforms_null_rejected(self) -> None:
        template = make_valid_template()
        template["platforms"] = None
        errors = validate_template(template, "test")
        self.assertIn("platforms", field_errors(errors))

    def test_platform_entry_not_object(self) -> None:
        template = make_valid_template()
        template["platforms"] = ["not-an-object"]
        errors = validate_template(template, "test")
        self.assertTrue(errors)

    def test_root_must_be_object(self) -> None:
        errors = validate_template(["not", "an", "object"], "test")
        self.assertEqual(len(errors), 1)
        self.assertIn("must be a JSON object", str(errors[0]))


class TestFieldBounds(unittest.TestCase):
    """Field length bounds mirroring the JSON Schema."""

    def test_name_too_long(self) -> None:
        template = make_valid_template()
        template["name"] = "A" * 201
        errors = validate_template(template, "test")
        self.assertIn("name", field_errors(errors))

    def test_name_at_max_length(self) -> None:
        template = make_valid_template()
        template["name"] = "A" * 200
        errors = validate_template(template, "test")
        self.assertEqual(errors, [], f"unexpected errors: {errors}")

    def test_description_too_long(self) -> None:
        template = make_valid_template()
        template["description"] = "A" * 2001
        errors = validate_template(template, "test")
        self.assertIn("description", field_errors(errors))

    def test_notes_too_long(self) -> None:
        template = make_valid_template()
        template["notes"] = "A" * 4001
        errors = validate_template(template, "test")
        self.assertIn("notes", field_errors(errors))

    def test_version_too_long(self) -> None:
        template = make_valid_template()
        template["version"] = "A" * 101
        errors = validate_template(template, "test")
        self.assertIn("version", field_errors(errors))

    def test_publisher_too_long(self) -> None:
        template = make_valid_template()
        template["publisher"] = "A" * 201
        errors = validate_template(template, "test")
        self.assertIn("publisher", field_errors(errors))

    def test_install_command_too_long(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["installCommand"] = '"{file}" ' + "A" * 2000
        errors = validate_template(template, "test")
        self.assertIn("installCommand", field_errors(errors))

    def test_detection_value_too_long(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["detectionValue"] = "A" * 2001
        errors = validate_template(template, "test")
        self.assertIn("detectionValue", field_errors(errors))


class TestTopLevelValidation(unittest.TestCase):
    def test_missing_required_fields(self) -> None:
        errors = validate_template({}, "test")
        fields = field_errors(errors)
        for expected in (
            "schemaVersion",
            "id",
            "name",
            "version",
            "publisher",
            "description",
            "category",
            "platforms",
        ):
            self.assertIn(expected, fields, f"expected error for missing {expected}")

    def test_unknown_top_level_field(self) -> None:
        template = make_valid_template()
        template["bogus"] = True
        errors = validate_template(template, "test")
        self.assertIn("bogus", field_errors(errors))

    def test_wrong_schema_version(self) -> None:
        template = make_valid_template()
        template["schemaVersion"] = 3
        errors = validate_template(template, "test")
        self.assertIn("schemaVersion", field_errors(errors))

    def test_invalid_template_id(self) -> None:
        for bad_id in ("AB", "-start-hyphen", "end-hyphen-", "UPPER_case", "a", "x" * 65):
            template = make_valid_template()
            template["id"] = bad_id
            errors = validate_template(template, "test")
            self.assertIn("id", field_errors(errors), f"expected id error for {bad_id!r}")

    def test_empty_name(self) -> None:
        template = make_valid_template()
        template["name"] = "   "
        errors = validate_template(template, "test")
        self.assertIn("name", field_errors(errors))

    def test_invalid_category(self) -> None:
        template = make_valid_template()
        template["category"] = "bogus"
        errors = validate_template(template, "test")
        self.assertIn("category", field_errors(errors))

    def test_empty_platforms_array(self) -> None:
        template = make_valid_template()
        template["platforms"] = []
        errors = validate_template(template, "test")
        self.assertIn("platforms", field_errors(errors))


class TestPlatformValidation(unittest.TestCase):
    def test_missing_platform_fields(self) -> None:
        template = make_valid_template()
        template["platforms"] = [{}]
        errors = validate_template(template, "test")
        fields = field_errors(errors)
        for expected in (
            "platform",
            "sourceType",
            "installCommand",
            "installMode",
            "detectionType",
            "detectionValue",
        ):
            self.assertIn(expected, fields, f"expected error for missing {expected}")

    def test_unknown_platform_field(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["bogus"] = 1
        errors = validate_template(template, "test")
        self.assertIn("bogus", field_errors(errors))

    def test_invalid_platform_value(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["platform"] = "freebsd"
        errors = validate_template(template, "test")
        self.assertIn("platform", field_errors(errors))

    def test_invalid_host_platform_value(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["hostPlatform"] = "freebsd"
        errors = validate_template(template, "test")
        self.assertIn("hostPlatform", field_errors(errors))

    def test_duplicate_platform_same_host(self) -> None:
        template = make_valid_template()
        template["platforms"].append(dict(template["platforms"][0]))
        errors = validate_template(template, "test")
        platform_errors = [e for e in errors if e.field == "platform"]
        self.assertTrue(
            any("duplicate" in e.message for e in platform_errors),
            f"expected duplicate platform error, got: {errors}",
        )

    def test_duplicate_platform_explicit_same_host(self) -> None:
        """Two entries with same platform AND same explicit hostPlatform."""
        template = make_valid_template()
        entry = dict(template["platforms"][0])
        entry["hostPlatform"] = "windows"
        template["platforms"] = [entry, dict(entry)]
        errors = validate_template(template, "test")
        platform_errors = [e for e in errors if e.field == "platform"]
        self.assertTrue(
            any("duplicate" in e.message for e in platform_errors),
            f"expected duplicate platform error, got: {errors}",
        )

    def test_duplicate_implicit_and_explicit_host(self) -> None:
        """Omitted hostPlatform defaults to platform; explicit same value collides."""
        template = make_valid_template()
        entry = dict(template["platforms"][0])
        entry["hostPlatform"] = "windows"
        template["platforms"] = [dict(template["platforms"][0]), entry]
        errors = validate_template(template, "test")
        platform_errors = [e for e in errors if e.field == "platform"]
        self.assertTrue(
            any("duplicate" in e.message for e in platform_errors),
            f"expected duplicate for implicit+explicit same host, got: {errors}",
        )

    def test_invalid_source_type(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["sourceType"] = "ftp"
        errors = validate_template(template, "test")
        self.assertIn("sourceType", field_errors(errors))

    def test_url_source_requires_download_url(self) -> None:
        template = make_valid_template()
        del template["platforms"][0]["downloadUrl"]
        errors = validate_template(template, "test")
        self.assertIn("downloadUrl", field_errors(errors))

    def test_url_source_forbids_object_id(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["objectId"] = "abc"
        errors = validate_template(template, "test")
        self.assertIn("objectId", field_errors(errors))

    def test_server_source_requires_object_id(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["sourceType"] = "server"
        del template["platforms"][0]["downloadUrl"]
        errors = validate_template(template, "test")
        self.assertIn("objectId", field_errors(errors))

    def test_server_source_forbids_download_url(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["sourceType"] = "server"
        template["platforms"][0]["objectId"] = "abc"
        errors = validate_template(template, "test")
        self.assertIn("downloadUrl", field_errors(errors))

    def test_manual_source_forbids_both(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["sourceType"] = "manual"
        template["platforms"][0]["objectId"] = "abc"
        errors = validate_template(template, "test")
        self.assertIn("objectId", field_errors(errors))
        self.assertIn("downloadUrl", field_errors(errors))

    def test_download_url_must_be_https(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["downloadUrl"] = "http://insecure.example.com/installer.exe"
        errors = validate_template(template, "test")
        self.assertIn("downloadUrl", field_errors(errors))

    def test_invalid_sha256(self) -> None:
        for bad_sha in ("xyz", "a" * 63, "a" * 65, "g" * 64):
            template = make_valid_template()
            template["platforms"][0]["sha256"] = bad_sha
            errors = validate_template(template, "test")
            self.assertIn("sha256", field_errors(errors), f"expected sha256 error for {bad_sha!r}")

    def test_invalid_size(self) -> None:
        for bad_size in (0, -1):
            template = make_valid_template()
            template["platforms"][0]["size"] = bad_size
            errors = validate_template(template, "test")
            self.assertIn("size", field_errors(errors), f"expected size error for {bad_size!r}")

    def test_install_command_requires_file_placeholder(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["installCommand"] = "installer.exe /quiet"
        errors = validate_template(template, "test")
        self.assertIn("installCommand", field_errors(errors))

    def test_install_command_placeholder_exactly_once(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["installCommand"] = '"{file}" /quiet "{file}"'
        errors = validate_template(template, "test")
        self.assertIn("installCommand", field_errors(errors))

    def test_invalid_install_mode(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["installMode"] = "wine"
        errors = validate_template(template, "test")
        self.assertIn("installMode", field_errors(errors))

    def test_proton_prefix_requires_linux_host(self) -> None:
        """proton-prefix with implicit host (platform=windows) must fail."""
        template = make_valid_template()
        template["platforms"][0]["installMode"] = "proton-prefix"
        errors = validate_template(template, "test")
        self.assertIn("installMode", field_errors(errors))

    def test_proton_prefix_rejects_explicit_windows_host(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["hostPlatform"] = "windows"
        template["platforms"][0]["installMode"] = "proton-prefix"
        errors = validate_template(template, "test")
        self.assertIn("installMode", field_errors(errors))

    def test_proton_prefix_accepts_linux_host_for_windows_target(self) -> None:
        """Windows game target + Linux host + proton-prefix is the correct Proton case."""
        template = make_valid_template()
        template["platforms"][0]["hostPlatform"] = "linux"
        template["platforms"][0]["installMode"] = "proton-prefix"
        template["platforms"][0]["detectionType"] = "proton-file"
        template["platforms"][0]["detectionValue"] = "C:\\windows\\system32\\test.dll"
        errors = validate_template(template, "test")
        self.assertEqual(errors, [], f"unexpected errors: {errors}")

    def test_invalid_detection_type(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["detectionType"] = "magic"
        errors = validate_template(template, "test")
        self.assertIn("detectionType", field_errors(errors))

    def test_empty_detection_value(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["detectionValue"] = "  "
        errors = validate_template(template, "test")
        self.assertIn("detectionValue", field_errors(errors))

    def test_registry_detection_requires_windows_host(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["hostPlatform"] = "linux"
        template["platforms"][0]["detectionType"] = "registry"
        errors = validate_template(template, "test")
        self.assertIn("detectionType", field_errors(errors))

    def test_proton_file_detection_requires_linux_host(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["detectionType"] = "proton-file"
        errors = validate_template(template, "test")
        self.assertIn("detectionType", field_errors(errors))

    def test_proton_file_accepts_linux_host(self) -> None:
        template = make_valid_template()
        template["platforms"][0]["hostPlatform"] = "linux"
        template["platforms"][0]["installMode"] = "proton-prefix"
        template["platforms"][0]["detectionType"] = "proton-file"
        template["platforms"][0]["detectionValue"] = "C:\\windows\\system32\\test.dll"
        errors = validate_template(template, "test")
        self.assertEqual(errors, [], f"unexpected errors: {errors}")


def make_v2_template(package_format: str = "tar") -> dict:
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


class TestPackageFormatV2(unittest.TestCase):
    """Schema v2 built-in native Linux package format validation."""

    def test_valid_v2_tar(self) -> None:
        errors = validate_template(make_v2_template("tar"), "test")
        self.assertEqual(errors, [], f"unexpected errors: {errors}")

    def test_valid_v2_deb(self) -> None:
        errors = validate_template(make_v2_template("deb"), "test")
        self.assertEqual(errors, [], f"unexpected errors: {errors}")

    def test_valid_v2_rpm(self) -> None:
        errors = validate_template(make_v2_template("rpm"), "test")
        self.assertEqual(errors, [], f"unexpected errors: {errors}")

    def test_valid_v2_appimage(self) -> None:
        errors = validate_template(make_v2_template("appimage"), "test")
        self.assertEqual(errors, [], f"unexpected errors: {errors}")

    def test_valid_v2_without_host_platform(self) -> None:
        """hostPlatform omitted defaults to platform (linux), which is valid."""
        template = make_v2_template("tar")
        del template["platforms"][0]["hostPlatform"]
        errors = validate_template(template, "test")
        self.assertEqual(errors, [], f"unexpected errors: {errors}")

    def test_valid_v2_command_detection(self) -> None:
        template = make_v2_template("tar")
        template["platforms"][0]["detectionType"] = "command"
        template["platforms"][0]["detectionValue"] = "{redist_dir}/bin/runtime-tool --version"
        errors = validate_template(template, "test")
        self.assertEqual(errors, [], f"unexpected errors: {errors}")

    def test_valid_v2_server_source(self) -> None:
        template = make_v2_template("tar")
        template["platforms"][0]["sourceType"] = "server"
        template["platforms"][0]["objectId"] = "abc-123"
        del template["platforms"][0]["downloadUrl"]
        errors = validate_template(template, "test")
        self.assertEqual(errors, [], f"unexpected errors: {errors}")

    def test_valid_v2_with_empty_install_command(self) -> None:
        """An explicit empty installCommand is allowed for built-in formats."""
        template = make_v2_template("tar")
        template["platforms"][0]["installCommand"] = ""
        errors = validate_template(template, "test")
        self.assertEqual(errors, [], f"unexpected errors: {errors}")

    def test_valid_v2_custom_command_still_works(self) -> None:
        """Schema v2 without packageFormat still supports custom install commands."""
        template = make_v2_template("tar")
        del template["platforms"][0]["packageFormat"]
        template["platforms"][0]["installCommand"] = '"{file}" --silent'
        errors = validate_template(template, "test")
        self.assertEqual(errors, [], f"unexpected errors: {errors}")

    def test_v2_package_format_requires_schema_version_2(self) -> None:
        template = make_v2_template("tar")
        template["schemaVersion"] = 1
        errors = validate_template(template, "test")
        self.assertIn("packageFormat", field_errors(errors))

    def test_v2_package_format_requires_linux_target(self) -> None:
        template = make_v2_template("tar")
        template["platforms"][0]["platform"] = "windows"
        template["platforms"][0]["hostPlatform"] = "windows"
        errors = validate_template(template, "test")
        self.assertIn("packageFormat", field_errors(errors))

    def test_v2_package_format_requires_linux_host(self) -> None:
        template = make_v2_template("tar")
        template["platforms"][0]["hostPlatform"] = "windows"
        errors = validate_template(template, "test")
        self.assertIn("packageFormat", field_errors(errors))

    def test_v2_package_format_requires_native_install_mode(self) -> None:
        template = make_v2_template("tar")
        template["platforms"][0]["installMode"] = "proton-prefix"
        errors = validate_template(template, "test")
        self.assertIn("packageFormat", field_errors(errors))

    def test_v2_package_format_rejects_manual_source(self) -> None:
        template = make_v2_template("tar")
        template["platforms"][0]["sourceType"] = "manual"
        del template["platforms"][0]["downloadUrl"]
        errors = validate_template(template, "test")
        self.assertIn("packageFormat", field_errors(errors))

    def test_v2_package_format_requires_sha256(self) -> None:
        template = make_v2_template("tar")
        del template["platforms"][0]["sha256"]
        errors = validate_template(template, "test")
        self.assertIn("sha256", field_errors(errors))

    def test_v2_package_format_rejects_non_empty_install_command(self) -> None:
        template = make_v2_template("tar")
        template["platforms"][0]["installCommand"] = "tar -xf {file}"
        errors = validate_template(template, "test")
        self.assertIn("installCommand", field_errors(errors))

    def test_v2_package_format_rejects_registry_detection(self) -> None:
        template = make_v2_template("tar")
        template["platforms"][0]["detectionType"] = "registry"
        errors = validate_template(template, "test")
        self.assertIn("packageFormat", field_errors(errors))

    def test_v2_package_format_rejects_proton_file_detection(self) -> None:
        template = make_v2_template("tar")
        template["platforms"][0]["detectionType"] = "proton-file"
        errors = validate_template(template, "test")
        self.assertIn("packageFormat", field_errors(errors))

    def test_v2_invalid_package_format_value(self) -> None:
        template = make_v2_template("tar")
        template["platforms"][0]["packageFormat"] = "zip"
        errors = validate_template(template, "test")
        self.assertIn("packageFormat", field_errors(errors))

    def test_v2_package_format_null_rejected(self) -> None:
        template = make_v2_template("tar")
        template["platforms"][0]["packageFormat"] = None
        errors = validate_template(template, "test")
        self.assertIn("packageFormat", field_errors(errors))

    def test_v1_without_install_command_rejected(self) -> None:
        """Schema v1 still requires installCommand for custom installs."""
        template = make_valid_template()
        del template["platforms"][0]["installCommand"]
        errors = validate_template(template, "test")
        self.assertIn("installCommand", field_errors(errors))


class TestUniqueIds(unittest.TestCase):
    def test_duplicate_ids_across_files(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            dir_path = Path(tmp)
            template = make_valid_template()
            for name in ("a.json", "b.json"):
                (dir_path / name).write_text(json.dumps(template), encoding="utf-8")
            errors = validate_unique_ids(sorted(dir_path.glob("*.json")))
            self.assertEqual(len(errors), 1)
            self.assertIn("duplicate template id", errors[0].message)

    def test_unique_ids_pass(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            dir_path = Path(tmp)
            for i, name in enumerate(("a.json", "b.json")):
                template = make_valid_template()
                template["id"] = f"test-runtime-{i}"
                (dir_path / name).write_text(json.dumps(template), encoding="utf-8")
            errors = validate_unique_ids(sorted(dir_path.glob("*.json")))
            self.assertEqual(errors, [])


class TestFixtures(unittest.TestCase):
    """Every fixture in fixtures/valid must pass; every fixture in fixtures/invalid must fail."""

    def test_valid_fixtures(self) -> None:
        valid_dir = FIXTURES_DIR / "valid"
        fixtures = sorted(valid_dir.glob("*.json"))
        self.assertTrue(fixtures, "no valid fixtures found")
        for fixture in fixtures:
            with self.subTest(fixture=fixture.name):
                data = json.loads(fixture.read_text(encoding="utf-8"))
                errors = validate_template(data, fixture.name)
                self.assertEqual(errors, [], f"{fixture.name} should be valid: {errors}")

    def test_invalid_fixtures(self) -> None:
        invalid_dir = FIXTURES_DIR / "invalid"
        fixtures = sorted(invalid_dir.glob("*.json"))
        self.assertTrue(fixtures, "no invalid fixtures found")
        for fixture in fixtures:
            with self.subTest(fixture=fixture.name):
                data = json.loads(fixture.read_text(encoding="utf-8"))
                errors = validate_template(data, fixture.name)
                self.assertTrue(errors, f"{fixture.name} should be invalid but passed")


if __name__ == "__main__":
    unittest.main(verbosity=2)
