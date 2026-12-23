# Headwater Redistributables

Community redistributable templates for the [Headwater](https://github.com/HerrBeef/drop) game library manager.

This repository contains versioned JSON templates that describe commonly required redistributable packages (such as DirectX, Visual C++ Runtimes, and .NET) along with their installation and detection rules. Templates contain **metadata and installation instructions only** — no binaries, no secrets.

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
| `schemaVersion` | integer | yes | Template schema version. Must be `1`. |
| `id` | string | yes | Stable unique identifier (lowercase alphanumeric + hyphens, 3–64 chars). Becomes `templateId` when imported into drop. |
| `name` | string | yes | Human-readable name. |
| `version` | string | yes | Version of the redistributable package (not the schema version). |
| `publisher` | string | yes | Organization that publishes the redistributable. |
| `description` | string | yes | What the package provides and why it may be needed. |
| `category` | string | yes | One of `runtime`, `driver`, `library`, `tool`, `other`. |
| `notes` | string | no | Free-text notes for reviewers and consumers. Use this to document manual install steps, licensing constraints, hash verification dates, and known issues. |
| `platforms` | array | yes | One or more platform configurations (see below). Each platform may appear at most once. |

### Platform configuration fields

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `platform` | string | yes | `windows`, `linux`, or `macos`. Use `windows` for native Windows installation and `linux` for Linux/Proton (Windows redistributables installed into a Proton prefix). |
| `sourceType` | string | yes | `server` (hosted on a drop server), `url` (external HTTPS download), or `manual` (user obtains and installs manually). |
| `objectId` | string | conditional | Required when `sourceType` is `server`. Must be omitted otherwise. |
| `downloadUrl` | string | conditional | Required when `sourceType` is `url`. Must be a valid HTTPS URL. Must be omitted otherwise. Prefer official vendor URLs. |
| `sha256` | string | no | SHA-256 of the installer (64 hex characters). Strongly recommended for `url` and `server` sources. Omit if not yet verified. |
| `size` | integer | no | File size in bytes. Used for display purposes. |
| `installCommand` | string | yes | Command template. The placeholder `{file}` is replaced with the local installer path at runtime and must appear exactly once. |
| `installMode` | string | yes | `native` (run directly on the host) or `proton-prefix` (run inside a Proton prefix; only valid on `linux`). |
| `detectionType` | string | yes | `file`, `registry`, `command`, or `proton-file`. |
| `detectionValue` | string | yes | Interpreted according to `detectionType`: a file path, a registry key path, a command, or a Windows-style path inside the Proton prefix. |

### Consistency rules enforced by the validator

- `proton-prefix` install mode is only valid when `platform` is `linux`.
- `registry` detection is only valid when `platform` is `windows`.
- `proton-file` detection is only valid when `platform` is `linux`.
- `sourceType: "url"` requires `downloadUrl` and forbids `objectId`.
- `sourceType: "server"` requires `objectId` and forbids `downloadUrl`.
- `sourceType: "manual"` forbids both `objectId` and `downloadUrl`.
- `downloadUrl` must use HTTPS.
- `sha256`, when present, must be exactly 64 hexadecimal characters.
- `installCommand` must contain `{file}` exactly once.
- Template `id` values must be unique across all files in `templates/`.
- Each `platform` value may appear at most once per template.

## Validation

The validator is dependency-free (Python 3 standard library only). Run it locally before opening a pull request:

```bash
# Validate all templates in templates/
python3 tools/validate.py --all

# Validate specific files
python3 tools/validate.py templates/microsoft-vcpp-2015-2022-x64.json

# Also check that the JSON Schema file itself is valid JSON
python3 tools/validate.py --all --schema

# Run the validator's unit tests
python3 tools/test_validate.py
```

CI runs the same commands on every pull request and on pushes to `main`.

## Seed templates

The following templates are provided as reviewed starting points:

| Template | Package | Source |
| --- | --- | --- |
| `microsoft-vcpp-2015-2022-x64.json` | Visual C++ 2015-2022 Redistributable (x64) | `url` (official Microsoft permalink) |
| `microsoft-vcpp-2015-2022-x86.json` | Visual C++ 2015-2022 Redistributable (x86) | `url` (official Microsoft permalink) |
| `microsoft-net-desktop-runtime-8-x64.json` | .NET Desktop Runtime 8 (x64) | `url` (official Microsoft permalink) |
| `microsoft-net-desktop-runtime-8-x86.json` | .NET Desktop Runtime 8 (x86) | `url` (official Microsoft permalink) |
| `microsoft-directx-enduser.json` | DirectX End-User Runtime (June 2010) | `manual` (two-step install, see notes) |

> **Warning:** Microsoft `aka.ms` permalinks always serve the *latest* release. The pinned `sha256` and `size` values in these templates were verified against the version listed in each template's `version` field on 2026-12-23. When Microsoft publishes a newer build, the permalink serves different bytes and the hash will no longer match. Reviewers must re-download, re-verify, and bump the version when updating these templates.

## Security expectations

- Templates must never contain binaries, credentials, tokens, or secrets.
- `downloadUrl` values must use HTTPS and should point to official vendor sources.
- SHA-256 hashes must be verified by downloading the file from the listed URL and computing the hash — never copied from untrusted third parties.
- Silent install commands should use documented vendor flags. Avoid commands that download and execute additional content from third-party sources.
- Templates using `manual` source must document why automated download or installation is not possible (e.g., licensing restrictions or multi-step installers).

See [CONTRIBUTING.md](CONTRIBUTING.md) for the contribution workflow and reviewer checklist.
