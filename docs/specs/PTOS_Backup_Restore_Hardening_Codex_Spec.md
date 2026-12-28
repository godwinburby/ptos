# PTOS Backup/Restore Hardening and Portability --- Codex Specification

**Target:** `godwinburby/ptos`\
**Related follow-up:** `godwinburby/ptos-android`\
**Proposed branch:** `feature/backup-restore-hardening`\
**Status:** Proposed; not implemented.

## 1. Objective

Harden PTOS's existing full-workspace and configuration-only
backup/restore functions. Establish ZIP archives as the simple, portable
interchange format between independent PTOS installations.

Long-term architecture: - PTOS remains an independently runnable,
mobile-friendly web application. - Termux continues using
`/storage/emulated/0/ptos-data`. - The Android APK uses Android private
app storage for its active workspace. - Termux and Android workspaces
are independent; no implicit live synchronization. - Users transfer data
through explicit full backup/export and restore/import. -
Configuration-only export/import transfers settings without personal
records.

Do not rewrite the subsystem, introduce a database, cloud dependency,
synchronization service, or unnecessary package dependency.

## 2. Governing principles

1.  Preserve PTOS's local-first, plain-text architecture.
2.  Prefer standard-library functionality and existing dependencies.
3.  Keep Android-specific storage and document-picker code in the
    Android repository.
4.  Treat user data as irreplaceable.
5.  A failed restore must leave the original workspace intact or stop
    before modifying it.
6.  Backups must be portable and must not depend on absolute source
    paths.
7.  Preserve supported legacy backup archives.
8.  Never silently delete unrelated workspace files.
9.  Never rely solely on Android Auto Backup for recovery.

## 3. Mandatory repository workflow

Before editing: - Inspect latest `main`, branches, open PRs, pending
changes where accessible, and relevant CI in both repositories. - Read
and follow applicable `AGENTS.md`/`agents.md` files. - Reconcile
conflicts with this specification; do not silently overwrite repository
guidance. - Inspect backup code, callers, config defaults, starter
files, and tests. - Confirm the actual configured backup folders and
intentionally excluded files.

Implementation rules: - Use a feature branch from latest `main`; never
work directly on PTOS `main`. - Add regression tests alongside
implementation. - Never weaken or delete tests to get green. - Run
`python -m pytest tests/ -q` and `node --test tests/js/*.test.js`;
report exact counts. - Include a `CHANGELOG.md` entry for product-file
changes. - LF line endings; one logical task; no unrelated edits. -
Review the complete diff. - Do not commit, push, or merge without
explicit user authorization and in accordance with current `AGENTS.md`.

## 4. Existing capabilities to preserve

PTOS already has: - Timestamped full ZIP backups of configured workspace
folders. - Config-only ZIP backups. - ZIP integrity checks and
temporary-file/rename creation. - Backup history, preview, download and
deletion. - Restore from an existing backup or uploaded ZIP. -
Config-only export/import. - Automatic pre-restore backup in the full
web restore route. - Config restore that creates a backup of current
config first. - Retention settings and automatic backup options.

The six core folders currently expected are `records/`, `config/`,
`templates/`, `journal/`, `todo/`, and `notes/`. Confirm the actual
defaults and configuration before relying on this list.

## 5. Workstream A --- full restore hardening

### A1. Validate completely before touching live data

-   Verify ZIP readability and CRC/integrity.
-   Reject absolute paths, traversal, malformed paths,
    duplicate/conflicting entries, symlinks and unsupported entry types.
-   Allow only explicitly supported top-level workspace folders.
-   Require mandatory folders (`config/` and `records/` under current
    rules).
-   Validate required content according to actual PTOS formats.
-   Apply reasonable limits to entry count, uncompressed size and
    compression ratio where safe.
-   Reject encrypted archives unless explicitly supported.
-   Never extract untrusted content directly into the live workspace.
-   Accept legitimate supported legacy archives; add compatibility
    fixtures.

### A2. Transactional restore and rollback

Implement staged restore: 1. Validate the archive fully. 2. Extract into
a unique staging directory. 3. Verify staged structure and contents. 4.
Create a recoverable snapshot of the current workspace. Do not subject
this snapshot to normal retention cleanup during the transaction. 5.
Replace the active workspace using a recoverable transaction strategy.
6. If any replacement step fails, automatically restore the original
workspace. 7. Verify the resulting workspace. 8. Only then report
success and clean temporary transaction data. 9. Retain the pre-restore
recovery snapshot under a deliberate retention policy.

A sequence of `rmtree()` and `copytree()` is not transactional. Consider
same-filesystem directory renames and a durable transaction
journal/marker. Do not claim atomicity across multiple directories
unless guaranteed.

If safe rollback cannot be guaranteed, abort before modifying live data.
Never guess which copy is authoritative when transaction state is
ambiguous; preserve all candidate copies and stop for manual recovery.

### A3. Define restore semantics

Document and test: - Folders present in the archive. - Existing folders
absent from the archive. - Unknown top-level files. - User files outside
configured backup folders. - Transient files. - Existing backups and
backup-state metadata.

Do not silently delete unlisted folders or arbitrary workspace files.
Choose a conservative policy.

### A4. Crash recovery

-   Detect incomplete restore transactions at startup.
-   Recover the last known-good workspace before normal writes resume.
-   Make recovery idempotent.
-   If state is ambiguous, preserve all copies and stop safely.
-   Log actions without logging personal record contents.

## 6. Workstream B --- configuration-only restore hardening

### B1. Strict validation

-   Every archive entry must be a regular file under `config/`.
-   Current config-only format permits `.toml` files only.
-   Reject absolute paths, traversal, backslashes/path tricks, duplicate
    paths, symlinks, unexpected directories and entries outside
    `config/`.
-   Validate containment specifically within the config directory, not
    merely within the workspace.
-   Use the same normalized path interpretation for validation and
    extraction.
-   Verify ZIP integrity.
-   Validate TOML syntax for files PTOS expects to parse.
-   Support optional files according to actual PTOS defaults.

### B2. Safe replacement

-   Stage and validate every file before touching current config.
-   Create a recoverable backup of current config and verify that it
    succeeded.
-   Replace configuration as a recoverable transaction.
-   On failure, restore the exact previous configuration.
-   Do not delete the current config directory before the replacement is
    ready.
-   Coordinate with existing file locks and atomic-write mechanisms.
-   Invalidate caches and emit change notifications only after success.

### B3. Starter-file review

Because config handling is affected, inspect matching starter files
under `starters/` for: - `config.toml` - `presets.toml` -
`queries.toml` - `schema.toml`

Update a starter only if fresh installations need a new setting,
structure or behaviour. Explain why any starter remains unchanged.

## 7. Workstream C --- archive manifest and format versioning

Add a small JSON manifest to new archives. Suggested fields: - `format`:
stable identifier, e.g. `ptos-backup` - `format_version`: integer -
`backup_type`: `full` or `config` - `created_at`: ISO-8601 timestamp -
`ptos_version`: application version or commit when available -
`included_paths`: explicit included folders/files - `file_count`:
archived file count, excluding manifest

Requirements: - Validate manifest structure and supported versions. -
Continue accepting supported legacy archives without a manifest. -
Reject unknown future major versions safely. - Never trust manifest
paths as authority for extraction. - Do not include personal record
contents or secrets. - Test valid, missing, malformed and unsupported
manifests. - Use only standard-library functionality unless a
demonstrated need justifies otherwise.

## 8. Workstream D --- portable import/export contract

Full workspace: - Export a full ZIP. - Import from a user-selected
ZIP. - Preview type, date, format version, included folders, file count
and size. - Explain that restore replaces the corresponding workspace
data. - Snapshot destination data before import. - Verify restore before
reporting success.

Configuration only: - Export configuration to ZIP. - Import
configuration from ZIP. - Preview files/settings being replaced. -
Clearly state that records, journal, todos and notes are not included. -
Preserve destination configuration before import.

UX: - Keep full restore and config restore distinct. - Require explicit
confirmation before destructive replacement. - Show progress/busy state
for long operations. - Show actionable errors. - Refresh relevant views
only after successful restore. - Users should not need to understand
internal paths.

## 9. Workstream E --- Android private-storage integration (separate future task)

This is not part of the PTOS core hardening PR unless explicitly
authorized as an expanded scope.

Target: - APK active workspace lives in Android app-private internal
storage. - Termux retains `/storage/emulated/0/ptos-data`. - Workspaces
remain independent; no simultaneous live sharing or implicit
synchronization. - Android uses Storage Access Framework (SAF) document
picker for user-selected ZIP import/export. - User can export full or
config-only ZIP to a chosen location. - User can select an existing ZIP
and import it. - Android-specific code handles URI streams and stages
files safely for the PTOS core. - PTOS core must not depend on Android
APIs. - Do not hardcode shared storage as the Android app's active
workspace. - Never delete or migrate the Termux workspace during setup,
import, migration or uninstall. - Explain that uninstalling the APK may
remove its private workspace; encourage periodic export. - Do not rely
solely on Android Auto Backup. - Keep the Termux installation and
launcher independently functional.

Before implementation, inspect Android `MainActivity.kt`, Python
adapter, manifest, Gradle config and Android `AGENTS.md`. Verify how the
adapter selects its workspace. Test SAF URI permissions, large files,
cancellation, interrupted transfer and lifecycle behaviour. Do not
assume existing web upload/download routes automatically provide SAF
support.

## 10. Required tests

Use temporary directories only; never run destructive restore tests
against a real user workspace.

Full backup: - Expected folders and nested files included. - Transient
files excluded. - Missing mandatory folders fail safely. - ZIP integrity
and manifest verified. - Legacy compatibility preserved. - Failed
creation leaves no misleading final archive.

Full restore: - Valid archive restores supported folders. -
Corrupt/invalid archive leaves live data unchanged. - Traversal,
absolute paths and unexpected top-level entries rejected. - Missing
mandatory folders rejected. - Duplicate/conflicting entries rejected. -
Staging failure leaves live data unchanged. - Replacement failure
triggers complete rollback. - Simulated interruption recovers safely and
idempotently. - Unlisted workspace files follow documented preservation
policy. - Uploaded and history-based restores have equivalent safety.

Config: - Only allowed files exported. - Valid archive restores. -
Invalid TOML rejected before replacement where applicable. - Non-config
paths, non-TOML entries, traversal, absolute paths and duplicate entries
rejected. - Nested paths either explicitly supported and safely
validated or rejected. - Failure restores exact old config. - Legacy
config archives remain supported.

Portability: - Backup from one temporary workspace restores into
another. - No absolute source path required. - Full and config restore
affect only their documented scope. - Manifest compatibility is
enforced.

Android follow-up: - SAF export creates a valid archive. - SAF import
reads selected archive. - Picker cancellation changes no data. -
Interrupted import does not leave partial live state. - No broad storage
permission needed for user-selected documents. - Termux workspace
remains untouched.

## 11. Acceptance criteria

Core hardening is complete only when: 1. Full restore validates and
stages before modifying live data. 2. Simulated failure at each
replacement stage leaves original data recoverable and automatically
restored, or safely aborts before modification. 3. Config archive paths
are strictly validated and rollback is tested. 4. Supported legacy
archives remain usable. 5. New archives have a validated version
manifest. 6. Cross-workspace restore passes tests. 7. Full Python and
JavaScript test suites pass with exact counts reported. 8. Changelog and
UI accurately describe behaviour. 9. Final diff has no unrelated
changes. 10. No real user data was used in destructive tests.

Android integration is accepted separately after its own tests, build,
device verification and policy review.

## 12. Non-goals

Do not add: - Cloud sync, accounts or server-side storage. - Database
migration. - Automatic background synchronization between Termux and
Android. - Proprietary backup format. - New third-party archive library
without demonstrated need. - Automatic deletion of old workspaces. -
Automatic import at startup. - Restore without explicit user
confirmation. - Changes to the Termux workspace path or launcher. -
Unrelated UI redesign.

## 13. Codex execution sequence

**Phase 0 --- audit only:** report latest repository state, applicable
`AGENTS.md` instructions, backup/restore call graph, exact folder scope,
tests, compatibility risks and conflicts. Do not edit files.

**Phase 1 --- plan:** propose implementation design and test matrix.
Wait for user approval if implementation was not explicitly authorized.

**Phase 2 --- core implementation:** complete Workstreams A--D in PTOS
only. Keep Workstream E separate.

**Phase 3 --- verification:** run focused tests and full required
suites, review diff, report exact test counts and limitations.

**Final report:** changed files, behaviour, compatibility, tests and
counts, known limitations, and remaining Android work. Never claim CI,
build or device verification unless actually performed.
