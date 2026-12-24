# Headwater Redistributables

Community redistributable templates for the [Headwater](https://github.com/HerrBeef/drop) game library manager.

This repository contains versioned JSON templates that describe commonly required redistributable packages (such as DirectX, Visual C++ Runtimes, .NET, and native Linux libraries) along with their installation and detection rules. Templates contain **metadata and installation instructions only** — no binaries, no secrets.

## Repository layout

```
schema/template.schema.json    JSON Schema (draft 2020-12) for template files
templates/*.json               Community redistributable templates
tools/validate.py              Dependency-free Python validator (stdlib only)
tools/test_validate.py         Unit tests for the validator
tools/fixtures/                Valid and invalid test fixtures
.github/workflows/validate.yml CI: validates templates and runs tests
```

## Template format

Each template is a single JSON object describing one redistributable package. The format aligns with the `Redistributable` and `RedistributablePlatform` models in [HerrBeef/drop](https://github.com/HerrBeef/drop).

### Top-level fields

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `schemaVersion` | integer | yes | Template schema version. Must be `1` or `2`. Version `1` supports custom install commands. Version `2` adds built-in native Linux package formats via `packageFormat`. |
| `id` | string | yes | Stable unique identifier (lowercase alphanumeric + hyphens, 3–64 chars). Becomes `templateId` when imported into drop. |
| `name` | string | yes | Human-readable name (max 200 chars). |
| `version` | string | yes | Version of the redistributable package (not the schema version). |
| `publisher` | string | yes | Organization that publishes the redistributable. |
| `description` | string | yes | What the package provides and why it may be needed (max 2000 chars). |
| `category` | string | yes | One of `runtime`, `driver`, `library`, `tool`, `other`. |
| `notes` | string | no | Free-text notes for reviewers and consumers (max 4000 chars). Document manual install steps, licensing constraints, hash verification dates, detection limitations, and known issues. |
| `platforms` | array | yes | One or more platform configurations (see below). Each `(platform, hostPlatform)` pair may appear at most once. |

### Platform configuration fields

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `platform` | string | yes | **Game target platform** — the platform of the game build this config applies to. One of `windows`, `linux`, `macos`. Aligns with the `Platform` enum in drop. |
| `hostPlatform` | string | no | **Host operating system** where the installation runs. One of `windows`, `linux`, `macos`. Defaults to the same value as `platform` when omitted. Set this when it differs from the game target — e.g. `platform: "windows"` + `hostPlatform: "linux"` describes installing a Windows redistributable inside a Proton prefix on a Linux host. |
| `sourceType` | string | yes | `server` (hosted on a drop server), `url` (external HTTPS download), or `manual` (user obtains and installs manually). |
| `objectId` | string | conditional | Required when `sourceType` is `server`. Must be omitted otherwise. |
| `downloadUrl` | string | conditional | Required when `sourceType` is `url`. Must be a valid HTTPS URL. Must be omitted otherwise. Prefer official vendor URLs. |
| `sha256` | string | conditional | SHA-256 of the installer (64 hex characters). **Required** when `packageFormat` is set. **Strongly recommended** for `url` and `server` sources with custom install commands — the drop client only verifies integrity when a hash is supplied. |
| `size` | integer | no | File size in bytes. Used for display purposes. |
| `installCommand` | string | conditional | Command template for custom installs. Required (with `{file}` exactly once) when `packageFormat` is omitted. Must be empty or omitted when `packageFormat` is set. The placeholder `{file}` is replaced with the local installer path at runtime. For `sourceType: "manual"` this field is informational — the client does not auto-execute it. |
| `installMode` | string | yes | `native` (run directly on the host) or `proton-prefix` (run inside a Proton prefix; only valid when the effective host platform is `linux`). Built-in package formats require `native`. |
| `packageFormat` | string | no | **Schema v2 only.** Built-in native Linux package format: `tar`, `deb`, `rpm`, or `appimage`. When set, the drop client installs the package natively without a custom install command. See [Built-in native Linux package formats](#built-in-native-linux-package-formats-schema-v2) below. |
| `detectionType` | string | yes | `file`, `registry`, `command`, or `proton-file`. Built-in package formats support `file` and `command` only. Make detection as specific as possible to avoid false positives from related packages. |
| `detectionValue` | string | yes | Interpreted according to `detectionType`: a file path, a registry key path, a command, or a Windows-style path inside the Proton prefix. File and command detection support `{install_dir}` (the game install directory) and `{redist_dir}` (the per-game redistributable root: `.headwater/redistributables/<redistributable-id>` inside the game install directory) placeholders. |

### Platform vs hostPlatform

The two dimensions are intentionally separate:

- **`platform`** = the game build's target platform. This aligns with how drop resolves redistributables: the client matches configs by the game version's platform.
- **`hostPlatform`** = the OS where the installation actually runs. When omitted, it defaults to `platform`.

Example: a Visual C++ redistributable needed by a Windows game has two entries —

| `platform` | `hostPlatform` | `installMode` | Meaning |
| --- | --- | --- | --- |
| `windows` | `windows` | `native` | Windows game on a Windows PC: install natively |
| `windows` | `linux` | `proton-prefix` | Windows game on Linux: install inside the Proton prefix |

> **Integration status:** `hostPlatform` and multi-entry templates are fully supported by drop as of [HerrBeef/drop#127](https://github.com/HerrBeef/drop/pull/127). Drop's data model stores `hostPlatform` on each platform configuration and enforces `@@unique([redistributableId, platform, hostPlatform])`, so separate Windows-host and Linux-host configs for the same game target platform can coexist. The desktop client resolves configs host-aware, matching on both the game target platform and the host OS.

### Built-in native Linux package formats (schema v2)

Schema version 2 introduces `packageFormat` for built-in native Linux packages, supported as of [HerrBeef/drop#129](https://github.com/HerrBeef/drop/pull/129). When `packageFormat` is set on a platform configuration, the drop client installs the package natively without executing a custom install command:

- **`tar`** — the archive is extracted into the per-game redistributable root.
- **`deb`** — the payload is extracted via `dpkg-deb --fsys-tarfile`; maintainer scripts are **not** executed.
- **`rpm`** — the payload is extracted via `rpm2archive`; maintainer scripts are **not** executed.
- **`appimage`** — the file is copied as `application.AppImage` into the per-game root and marked executable. It is **not** executed or automatically extracted during installation.

**Requirements for built-in package formats:**

- `schemaVersion` must be `2`.
- `platform` and effective `hostPlatform` must both be `linux`.
- `installMode` must be `native`.
- `sourceType` must be `url` or `server` (not `manual`).
- `sha256` is **required** (mandatory integrity verification).
- `installCommand` must be empty or omitted.
- `detectionType` must be `file` or `command`.

**Per-game installation:** Built-in packages are installed per user and per game under `.headwater/redistributables/<redistributable-id>` inside the game install directory. Root, `sudo`, and system-wide package managers (`dpkg -i`, `rpm -i`) are **not** used. Installation uses private staging directories with atomic replacement.

**Detection placeholders:** File and command detection support `{install_dir}` (the game install directory) and `{redist_dir}` (the per-game redistributable root) placeholders. For example, `{redist_dir}/usr/lib/libruntime.so` checks for a library inside the per-game root.

**Environment variables:** Built-in command detection and native Linux game launches receive per-game `LD_LIBRARY_PATH`, `PKG_CONFIG_PATH`, and `PATH` entries pointing at directories inside `.headwater/redistributables/`, plus a `HEADWATER_REDIST_ROOT` variable. This allows games to find libraries and tools installed by built-in packages without system-wide installation.

### Consistency rules enforced by the validator

- `proton-prefix` install mode requires the effective host platform (`hostPlatform`, or `platform` when `hostPlatform` is omitted) to be `linux`.
- `registry` detection requires the effective host platform to be `windows`.
- `proton-file` detection requires the effective host platform to be `linux`.
- `sourceType: "url"` requires `downloadUrl` and forbids `objectId`.
- `sourceType: "server"` requires `objectId` and forbids `downloadUrl`.
- `sourceType: "manual"` forbids both `objectId` and `downloadUrl`.
- `downloadUrl` must use HTTPS.
- `sha256`, when present, must be exactly 64 hexadecimal characters.
- `installCommand` must contain `{file}` exactly once when `packageFormat` is omitted; must be empty or omitted when `packageFormat` is set.
- `packageFormat` requires `schemaVersion: 2`, Linux target and host platforms, `native` install mode, a `url` or `server` source, a valid `sha256`, and `file` or `command` detection.
- Template `id` values must be unique across all files in `templates/`.
- Each `(platform, effective hostPlatform)` pair may appear at most once per template.
- All required fields must be present, non-null, and of the correct type. Field length bounds mirror the JSON Schema.

### Importing templates into drop

As of [HerrBeef/drop#127](https://github.com/HerrBeef/drop/pull/127), drop supports validated community-template import and on-demand synchronization:

- **Administrator-driven HTTPS import:** A drop administrator supplies an HTTPS URL to a template JSON file. The server validates the template against the same rules enforced by this repository's validators before storing it.
- **On-demand synchronization:** Administrators can re-sync a previously imported template from its source URL, picking up upstream updates. Duplicate-import protection prevents accidental re-import of the same template ID, and configuration replacement is atomic.
- **Windows argument parsing:** The drop Windows executor parses installer arguments before substituting `{file}`, so quoted paths (e.g. `"{file}"`) and paths containing spaces are preserved correctly. Existing MSI `cmd /C` behavior is unchanged.
- **Host-aware resolution:** The desktop client matches platform configurations by both the game target `platform` and the `hostPlatform`, so Windows-on-Windows and Windows-on-Linux (Proton) configs for the same game resolve independently.

## Trust model

**Templates are executable content.** The `installCommand` field contains arbitrary commands that the drop client executes on the user's machine when Auto install behavior is enabled. Treat templates with the same scrutiny as any code contribution. Built-in package formats (`packageFormat`) do not execute arbitrary commands — the client extracts archives or copies files directly — but still require careful review of download URLs, hashes, and detection rules.

- **Review before merging.** Every template change should be reviewed by a maintainer who verifies the download URL, hash, install command, and detection rule (see [CONTRIBUTING.md](CONTRIBUTING.md)).
- **Prefer Ask over Auto.** The drop client's default redistributable behavior is Ask, which prompts the user before installing. Users who enable Auto implicitly trust every imported template. Document this implication when sharing templates.
- **Hashes are the integrity boundary.** The drop client verifies SHA-256 only when a hash is supplied. Templates without a `sha256` deliver unverified installers. While the schema keeps `sha256` optional (to allow in-progress contributions), reviewers should not approve `url`/`server` templates without a verified hash.
- **No secrets, no binaries.** Templates must never contain credentials, tokens, license keys, or redistributable binaries. Download URLs must be HTTPS and point to official vendor sources.
- **Manual sources shift trust to the user.** `sourceType: "manual"` templates do not auto-download or auto-execute; the user obtains and runs the installer themselves. The template's notes must include the official source URL and clear instructions.

## Validation

Two complementary validators ensure templates are correct:

1. **`tools/validate.py`** — dependency-free (Python 3 standard library only), used for local development. Enforces all documented constraints: field types, null checks, enum values, length bounds, patterns, cross-field rules, unique template IDs, and unique `(platform, hostPlatform)` pairs.
2. **`tools/validate_schema.py`** — validates templates against `schema/template.schema.json` using the reference [`jsonschema`](https://python-jsonschema.readthedocs.io/) library (Draft 2020-12). Used in CI to catch drift between the schema and the custom validator. Requires `pip install jsonschema rfc3986-validator` (the latter registers the URI format checker for `format: "uri"` assertions).

The JSON Schema is the formal specification and includes conditional (`allOf`/`if`/`then`) rules for source-type requirements and host-platform consistency. `tools/test_schema_parity.py` verifies that both validators agree on a comprehensive set of valid and invalid cases. `tools/check_ecma262_patterns.js` compiles every schema pattern with Node's `RegExp` in Unicode mode to verify ECMA-262 compatibility (JSON Schema specifies ECMA-262 regex; Python-specific constructs like `\A`/`\Z` would break JavaScript consumers).

```bash
# Custom validator (stdlib only, no dependencies)
python3 tools/validate.py --all --schema
python3 tools/test_validate.py

# Reference schema validation (requires: pip install jsonschema rfc3986-validator)
python3 tools/validate_schema.py --all
python3 tools/test_schema_parity.py

# ECMA-262 pattern compatibility (requires: Node.js)
node tools/check_ecma262_patterns.js
```

CI runs all five commands on every pull request and on pushes to `main`.

### Validator parity — known gaps

A small number of rules differ between the two validators:

**Custom-validator-only** (not expressible in Draft 2020-12 JSON Schema):
- **Unique `(platform, hostPlatform)` pairs** within a template — cross-item uniqueness on a computed key is not expressible in JSON Schema.
- **Unique template IDs across files** — a cross-file check, out of scope for a single-document schema.

**Schema-only** (the custom stdlib validator intentionally uses simpler checks):
- **RFC 3986 URI format** — the schema's `format: "uri"` (asserted in CI via `rfc3986-validator`) catches invalid percent-encoding and other RFC violations that the custom validator's regex-only URL check (`\Ahttps://[^\s]+\Z`) does not. For example, `https://example.com/%zz` is rejected by the schema but accepted by the custom validator. CI installs `rfc3986-validator` and `tools/test_schema_parity.py` includes a test that fails if the URI checker is unavailable.

All other rules are verified for parity in both directions by `tools/test_schema_parity.py` (91 tests).

## Seed templates

The following templates are provided as reviewed starting points:

| Template | Package | Source | Schema |
| --- | --- | --- | --- |
| `microsoft-vcpp-2015-2022-x64.json` | Visual C++ 2015-2022 Redistributable (x64) | `url` (official Microsoft permalink) | v1 |
| `microsoft-vcpp-2015-2022-x86.json` | Visual C++ 2015-2022 Redistributable (x86) | `url` (official Microsoft permalink) | v1 |
| `microsoft-net-desktop-runtime-8-x64.json` | .NET Desktop Runtime 8 (x64) | `url` (official Microsoft permalink) | v1 |
| `microsoft-net-desktop-runtime-8-x86.json` | .NET Desktop Runtime 8 (x86) | `url` (official Microsoft permalink) | v1 |
| `microsoft-directx-enduser.json` | DirectX End-User Runtime (June 2010) | `manual` (two-step install, see notes) | v1 |
| `libsdl2-linux-tar.json` | Simple DirectMedia Layer 2 (Linux) | `url` (official SDL GitHub release) | v2 (`tar`) |
| `openal-soft-linux-deb.json` | OpenAL Soft (Linux) | `url` (official OpenAL Soft release) | v2 (`deb`) |
| `bullet-physics-linux-rpm.json` | Bullet Physics (Linux) | `url` (official Bullet release) | v2 (`rpm`) |
| `game-modding-tool-appimage.json` | Game Modding Tool (AppImage) | `url` (official project release) | v2 (`appimage`) |

> **Warning:** Microsoft `aka.ms` permalinks always serve the *latest* release. The pinned `sha256` and `size` values in these templates were verified against the version listed in each template's `version` field on 2026-12-23. When Microsoft publishes a newer build, the permalink serves different bytes and the hash will no longer match. Reviewers must re-download, re-verify, and bump the version when updating these templates. Immutable versioned URLs would be safer; contributions improving this are welcome.
>
> **Note:** .NET detection values are version-specific (they check for the exact shared framework directory, e.g. `Microsoft.WindowsDesktop.App\8.0.34`). When bumping the .NET version, update `detectionValue` to match.

## Security expectations

- Templates must never contain binaries, credentials, tokens, or secrets.
- `downloadUrl` values must use HTTPS and should point to official vendor sources.
- SHA-256 hashes must be verified by downloading the file from the listed URL and computing the hash — never copied from untrusted third parties.
- Silent install commands should use documented vendor flags. Avoid commands that download and execute additional content from third-party sources.
- Templates using `manual` source must document why automated download or installation is not possible (e.g., licensing restrictions or multi-step installers).
- Quote the `{file}` placeholder in `installCommand` when the installer path may contain spaces.

See [CONTRIBUTING.md](CONTRIBUTING.md) for the contribution workflow and reviewer checklist.
