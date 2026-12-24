# Contributing to Headwater Redistributables

Thank you for contributing community redistributable templates. This document describes the contribution workflow, the template format, and what reviewers will check.

## Contribution workflow

1. **Fork and branch.** Create a branch from `main` for your change.
2. **Add or update a template** in `templates/`. One file per redistributable package. Use a descriptive filename matching the template `id` (e.g., `microsoft-vcpp-2015-2022-x64.json`).
3. **Validate locally.** Run the validator and tests before opening a PR:

   ```bash
   python3 tools/validate.py --all --schema
   python3 tools/test_validate.py
   ```

4. **Open a pull request** against `main`. CI runs the same validation automatically.
5. **Address review feedback.** Reviewers will verify the items in the checklist below.

## Template guidelines

- **One package per template.** If a vendor ships separate x86 and x64 installers, create separate templates (the drop data model has no architecture dimension on platform entries).
- **Use stable, unique IDs.** The `id` field is the permanent identifier. Do not reuse or change the `id` of an existing template; create a new template instead.
- **Bump `version` when the package changes.** When updating a template for a newer vendor release, update `version`, `sha256`, and `size` together and note the verification date in `notes`.
- **Prefer official vendor sources.** Use the vendor's own download URLs. Avoid third-party mirrors.
- **Use `manual` when automation is not possible.** If the vendor license prohibits automated download, or the installer cannot be silently installed with a single command, use `sourceType: "manual"` and explain why in `notes`. Include the official download URL and any reference hash in `notes`.
- **No binaries or secrets.** Templates contain metadata only. Never commit installer files, license keys, tokens, or credentials.

## Reviewer checklist

Reviewers should verify the following before approving a template:

- [ ] **Download URL** is reachable, uses HTTPS, and points to an official vendor source.
- [ ] **SHA-256 hash** (if present) matches the file served by the URL. Verify by downloading the file and running `sha256sum <file>` — do not trust hashes copied from third parties.
- [ ] **File size** (if present) matches the downloaded file size in bytes.
- [ ] **Package version** matches the version of the file served by the URL (check the installer's file properties or vendor release notes).
- [ ] **Silent install command** uses documented vendor flags and contains `{file}` exactly once, quoted (`"{file}"`) when the path may contain spaces. Test the command manually on a clean system if possible.
- [ ] **Detection rule** reliably distinguishes installed from not-installed states and is specific enough to avoid false positives from related packages (e.g., check for a specific runtime version, not just the presence of a related tool). Verify the file path, registry key, or command on a system with and without the redistributable.
- [ ] **Platform consistency**: `platform` is the game target platform; `hostPlatform` (when set) is the host OS. `proton-prefix` install mode and `proton-file` detection require a Linux host; `registry` detection requires a Windows host. For Windows games on Linux, use `platform: "windows"` + `hostPlatform: "linux"`.
- [ ] **Built-in package formats** (schema v2, when `packageFormat` is set): `schemaVersion` is `2`, `platform` and `hostPlatform` are both `linux`, `installMode` is `native`, `sourceType` is `url` or `server`, `sha256` is present and valid, `installCommand` is empty or omitted, and `detectionType` is `file` or `command`. Verify the detection value uses `{redist_dir}` or `{install_dir}` placeholders appropriately for per-game paths.
- [ ] **Manual source justification**: templates using `sourceType: "manual"` include a clear explanation in `notes`.
- [ ] **No secrets or binaries** are included in the template file.
- [ ] **Validator and tests pass**: `python3 tools/validate.py --all --schema` and `python3 tools/test_validate.py`.

## A note on stable permalinks

Some vendors (notably Microsoft) provide stable permalink URLs (e.g., `https://aka.ms/...`) that always serve the latest release. Templates using these URLs will silently break hash verification when the vendor publishes an update. When reviewing or updating such templates:

1. Download the file from the permalink.
2. Compute the SHA-256 and note the file size.
3. Determine the package version (from the installer's file properties or vendor release notes).
4. Update `version`, `sha256`, `size`, and the verification date in `notes` together.

## Questions?

Open an issue in this repository or reach out via the [HerrBeef/drop](https://github.com/HerrBeef/drop) project.
