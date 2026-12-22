# Architecture & Technical Documentation

This document explains how **Apple Shared Album Backup** works internally, how files and metadata are structured on disk, how storage deduplication and security controls operate, and how developers can extend and test the codebase.

For domain terminology, see [GLOSSARY.md](../GLOSSARY.md).

---

## 1. Design Goals & Principles

- **Read-only, zero-credential backups**: Python never prompts for, stores, or transmits Apple ID credentials. Authentication and iCloud syncing are handled exclusively by macOS Photos.app; `osxphotos` reads the local Photos database in read-only mode.
- **Single-copy deduplicated storage**: Original media files are stored once per album in `albums/<album-id>/media/` and reused across all backup runs. Browser-friendly MP4 transcodes and JPEG previews are cached once by content hash in `albums/<album-id>/derived/<sha256-prefix>/`.
- **Self-contained root layout**: All configuration, media, snapshots, and generated HTML live inside the same working root directory by default—no separate temporary export folder is created.
- **Point-in-time history & removal retention**: Each backup run writes a lightweight JSON snapshot under `albums/<album-id>/snapshots/<run-id>/`. Media deleted remotely from a Shared Album is recorded in `removals` for newer snapshots while its file remains preserved in `media/` so historical snapshots stay intact.
- **Offline static HTML timeline**: The rendered gallery (`site/index.html` and `site/history/<album-id>/<run-id>.html`) works directly over `file://` in Safari or any modern browser with zero backend server and zero outbound network requests.

---

## 2. System Architecture

### Component Overview

```mermaid
flowchart TD
    iCloud[(iCloud Photos)]
    Photos["macOS Photos.app"]
    CLI["cli.py (setup / preflight / backup / render / clean)"]
    Config["config.py (albums.json & ID validation)"]
    Preflight["preflight.py (environment & album checks)"]
    MacOS["macos.py (osxphotos wrapper & report parser)"]
    Template["osxphotos_metadata_template.py (comments & likes serializer)"]
    Adapter["icloud.py (MacPhotosExportAdapter)"]
    Snapshot["snapshot.py (SnapshotService & rendition cache)"]
    Media["albums/<album-id>/media/"]
    Derived["albums/<album-id>/derived/<sha256-prefix>/"]
    Snapshots["albums/<album-id>/snapshots/<run-id>/"]
    Renderer["renderer.py (static HTML generator)"]
    Site["site/index.html & site/history/<album-id>/<run-id>.html"]

    iCloud -->|Mac-managed sync| Photos
    CLI --> Config
    CLI --> Preflight
    Preflight -->|osxphotos albums --json| MacOS
    CLI --> MacOS
    MacOS -->|osxphotos export --shared --update --report| Photos
    Template -.->|description-template hook| MacOS
    MacOS -->|Incremental media + JSON sidecars| Media
    CLI --> Snapshot
    Snapshot --> Adapter
    Adapter --> Media
    Snapshot -->|sips / ffmpeg cached by SHA-256| Derived
    Snapshot -->|manifest.json + sidecar JSONs| Snapshots
    CLI --> Renderer
    Media --> Renderer
    Derived --> Renderer
    Snapshots --> Renderer
    Renderer --> Site
```

### Backup Run Sequence

```mermaid
sequenceDiagram
    participant User
    participant CLI as cli.py
    participant Pre as preflight.py
    participant OSX as osxphotos (macos.py)
    participant Snap as SnapshotService (snapshot.py)
    participant Ren as renderer.py

    User->>CLI: apple-share-album-backup backup [--album-id | --all]
    CLI->>CLI: Load albums.json (or prompt with discovered Shared Albums)
    loop For each target album
        CLI->>Pre: run_preflight(config, album_name, destination)
        Pre->>OSX: osxphotos albums --json
        Pre-->>CLI: PreflightCheck results (fail on required, warn on optional)
        CLI->>OSX: osxphotos export <media_dir> --shared --update --sidecar json --report <tmp_report>
        OSX-->>CLI: Updated media + JSON sidecars + export report JSON
        CLI->>CLI: parse_export_report(tmp_report) -> active_media set
        CLI->>Snap: import_export(album, run_id, media_dir, previous_media, active_media)
        Snap->>Snap: Hash files, skip copies if already in media/, cache sips/ffmpeg outputs in derived/
        Snap->>Snap: Compute removals = previous_ids - active_ids
        Snap->>Snap: Write snapshots/<run-id>/manifest.json & per-media *.json
        CLI->>CLI: Delete temporary .osxphotos_report_<run-id>.json
    end
    CLI->>Ren: render_timeline(backup_root, render_root)
    Ren-->>User: site/index.html + site/history/<album-id>/<run-id>.html
```

---

## 3. Directory & File Hierarchy

By default, all files live inside the working root directory (configurable via `--config`, `--backup-root`, and `--render-root`):

```text
<root>/
├── albums.json                                  # Configured Shared Albums (id, name, optional export_path)
├── albums/
│   └── <album-id>/
│       ├── manifest.json                        # Copy of the latest snapshot's manifest.json
│       ├── media/                               # Single shared media store (1 copy across all runs)
│       │   ├── .osxphotos_export.db             # osxphotos incremental --update database
│       │   ├── IMG_0001.JPG                     # Original exported media
│       │   ├── IMG_0001.JPG.json                # osxphotos sidecar (EXIF + embedded comments/likes)
│       │   ├── IMG_0002.HEIC
│       │   ├── IMG_0003.MOV
│       │   └── versions/                        # Created only if a filename's bytes ever change
│       │       └── <sha256-16>/
│       │           └── <filename>
│       ├── derived/                             # Content-addressed browser/preview cache
│       │   └── <sha256-16>/
│       │       ├── <stem>.browser.mp4           # H.264/yuv420p + AAC MP4 from ffmpeg (for MOV/AVI)
│       │       └── <stem>.preview.jpg           # JPEG preview from sips (HEIC/RAW) or ffmpeg (video poster)
│       └── snapshots/                           # Point-in-time backup runs (JSON metadata only)
│           ├── 2026-12-21T01-00-00Z/
│           │   ├── manifest.json
│           │   ├── IMG_0001.JPG.json
│           │   ├── IMG_0002.HEIC.json
│           │   └── IMG_0003.MOV.json
│           └── 2026-12-22T01-00-00Z/
│               ├── manifest.json
│               └── IMG_0001.JPG.json            # References ../../media/IMG_0001.JPG
└── site/
    ├── index.html                               # Combined latest timeline with history panel, search, filters
    └── history/
        └── <album-id>/
            ├── 2026-12-21T01-00-00Z.html        # Point-in-time snapshot page
            └── 2026-12-22T01-00-00Z.html
```

### Backward Compatibility
- **Legacy snapshots**: Earlier versions copied media directly into `albums/<album-id>/snapshots/<run-id>/` without a `media_path` field in the sidecar JSON. `renderer.py` checks `media_path` first and falls back to resolving files inside `snapshots/<run-id>/`, so older snapshots continue to render unchanged.
- **Legacy `albums.json` with `export_path`**: If an album entry specifies a custom `export_path` outside `albums/<album-id>/media/`, `backup` still exports there, uses Copy-on-Write cloning (`/bin/cp -c -p` on macOS APFS or Linux `FICLONE` ioctl, falling back to `shutil.copy2`) when deduplicating into `media/`, and prints a tip explaining how to remove `export_path`.

---

## 4. Module Reference

| Module | Responsibility |
| --- | --- |
| [`src/apple_share_album_backup/cli.py`](../src/apple_share_album_backup/cli.py) | CLI entry point (`apple-share-album-backup`) implementing `setup`, `preflight`, `backup`, `render`, and `clean`, interactive Shared Album discovery (`_prompt_album_name`), multi-album `--all` orchestration, and run summaries. |
| [`src/apple_share_album_backup/config.py`](../src/apple_share_album_backup/config.py) | Loads and writes `albums.json`, merges albums additively in `create_album_setup`, generates deterministic ASCII IDs for non-ASCII album names (`slugify_album_id`), and enforces path-segment safety (`validate_path_segment`). |
| [`src/apple_share_album_backup/preflight.py`](../src/apple_share_album_backup/preflight.py) | Runs pre-backup diagnostics (macOS, `osxphotos`, `sips`, optional `ffmpeg`, config file, exact Shared Album presence via JSON, writable destination + free space, Photos library) with required (`[FAIL]`) vs optional (`[WARN]`) severity. |
| [`src/apple_share_album_backup/macos.py`](../src/apple_share_album_backup/macos.py) | Wraps `osxphotos albums --json` (`list_albums`, `list_shared_albums`) and `osxphotos export` (`export_shared_album`) with `--shared --sidecar json --download-missing --update --touch-file --exportdb --report`, and parses the JSON export report (`parse_export_report`). |
| [`src/apple_share_album_backup/osxphotos_metadata_template.py`](../src/apple_share_album_backup/osxphotos_metadata_template.py) | Packaged template function hooked via `--description-template` to serialize each photo's description, comments, and likes into `<osxphotos-metadata>...</osxphotos-metadata>` inside the `osxphotos` JSON sidecar. (Re-exported by [`scripts/osxphotos_metadata_template.py`](../scripts/osxphotos_metadata_template.py) for backward compatibility.) |
| [`src/apple_share_album_backup/icloud.py`](../src/apple_share_album_backup/icloud.py) | Defines `ReadOnlyExportSource` and `MacPhotosExportAdapter`, which validates exported directories and enumerates non-hidden media files without accessing iCloud. |
| [`src/apple_share_album_backup/snapshot.py`](../src/apple_share_album_backup/snapshot.py) | Implements `SnapshotService` (`create`, `import_export`) and `generate_browser_video`: parses sidecars and EXIF, deduplicates original media into `media/` (with content versioning in `media/versions/`), caches `sips`/`ffmpeg` outputs (H.264 + AAC audio) in `derived/<sha256-16>/`, links Live Photo video posters to their paired photo previews, computes `removals`, and writes snapshot manifests/sidecars. |
| [`src/apple_share_album_backup/renderer.py`](../src/apple_share_album_backup/renderer.py) | Generates self-contained static HTML pages (`site/index.html` and `site/history/<album-id>/<run-id>.html`) with relative cache-busted asset paths, a compact single-line top bar, cascading multi-select filters, snapshot history popover, removal notices, fixed bottom pagination / `↑ Top` dock, offline 4-theme dropdown (`Auto`, `Light`, `Dark`, `Cyberpunk 2077`, `Evangelion`), modal lightbox, and EXIF inspection. |

---

## 5. Key Technical Mechanics

### 5.1 Configuration (`albums.json`)
```json
{
  "albums": [
    {
      "id": "family",
      "name": "Family"
    }
  ]
}
```
- `id`: Safe single path segment (`^[A-Za-z0-9._-]+$`, never `.` or `..`). Generated automatically from `name` via lowercase ASCII slugification; non-ASCII names (e.g. `"家庭相簿"`) fall back to a deterministic `album-<sha256[:8]>` ID.
- `name`: Exact Shared Album name in macOS Photos.
- `export_path` *(optional)*: Only needed if you intentionally want `osxphotos` to export into an external directory rather than `albums/<album-id>/media/`.

### 5.2 Comment, Like, and EXIF Extraction Pipeline
`osxphotos export --sidecar json` writes an ExifTool-style JSON sidecar per exported item without invoking the external `exiftool` binary. To preserve Shared Album comments and likes alongside EXIF metadata in one pass:
1. `macos.py` passes `--description-template {function:<template_path>::render}`.
2. `osxphotos_metadata_template.render()` serializes `description`, `comments`, and `likes` as JSON wrapped in `<osxphotos-metadata>...</osxphotos-metadata>`, escaping `</` as `<\/` so user text cannot terminate the delimiter early.
3. `SnapshotService.import_export()` extracts that JSON payload (using `re.DOTALL`), pulls `EXIF:*` and `File:*` keys from the sidecar, and resolves timestamps from `EXIF:DateTimeOriginal` / `EXIF:CreateDate` / `IPTC:DateCreated` (falling back to file mtime).
4. Live Photo components (e.g., `IMG_0004.JPG` + `IMG_0004.mov`) share metadata by matching on filename stem when only the still image carries a sidecar.

### 5.3 Deduplication, Versioning, and Removal Tracking
- **Zero-copy direct export**: When `export_root` is `albums/<album-id>/media/`, `osxphotos --update` skips unchanged files using `.osxphotos_export.db` and `SnapshotService` leaves files in place without copying.
- **Accurate removal detection without `--cleanup`**: Passing `--cleanup` to `osxphotos` would delete removed photos from `media/`, breaking older snapshots. Instead, `cli.py` passes `--report <media_dir>/.osxphotos_report_<run-id>.json`, parses every `exported` / `skipped` / `updated` / `new` media file into `active_media`, and deletes the temporary report file in a `finally` block. Any item present in `previous_media` but absent from `active_media` is recorded in `removals` while its file stays intact in `media/`.
- **Content-addressed versioning**: When importing from an external `export_root`, if `media/<filename>` already exists with different bytes (different SHA-256), the new version is stored at `media/versions/<sha256[:16]>/<filename>` so earlier snapshots continue pointing to their original bytes.
- **Derived rendition caching**: Transcoded MP4s (`.mov`/`.avi` → `<stem>.browser.mp4` via `ffmpeg` with H.264 video and optional primary AAC audio via `-map 0:a:0?`) and JPEG previews (`.heic`/`.heif`/RAW via `sips`, or video poster frame at `t=1s` via `ffmpeg`) are stored in `derived/<sha256[:16]>/`. On subsequent runs, if the source file's hash is unchanged and the derived file already exists and is non-empty, `ffmpeg` and `sips` are skipped completely.

### 5.4 Snapshot Schemas

**`albums/<album-id>/snapshots/<run-id>/manifest.json`** (and latest copy at `albums/<album-id>/manifest.json`):
```json
{
  "schema": 1,
  "album_id": "family",
  "album_name": "Family",
  "run_id": "2026-12-22T01-00-00Z",
  "status": "complete",
  "media_count": 1,
  "media": [
    {
      "id": "IMG_9081.MOV",
      "filename": "IMG_9081.MOV",
      "uploaded_at": "2024-09-29T09:05:01+00:00",
      "components": ["IMG_9081.MOV"],
      "description": "At the park",
      "exif": {"EXIF:Make": "Apple"},
      "media_path": "../../media/IMG_9081.MOV",
      "sha256": "e3b0c44298fc1c149afbf4c8996fb924...",
      "preview": "../../derived/e3b0c44298fc1c14/IMG_9081.preview.jpg",
      "browser": "../../derived/e3b0c44298fc1c14/IMG_9081.browser.mp4"
    }
  ],
  "removals": ["IMG_0002.JPG"]
}
```

**`albums/<album-id>/snapshots/<run-id>/<filename>.json`**:
Includes all fields from the item's manifest entry plus:
```json
{
  "comments": [{"user_name": "Alice", "text": "Lovely"}],
  "reactions": [{"user_name": "Bob"}],
  "removed": false
}
```

### 5.5 Static Timeline Renderer
- **Index vs History**: `render_timeline()` scans every album under `albums/`, writes one collision-free page per album snapshot at `site/history/<album-id>/<run-id>.html`, and combines the newest snapshot from each album into `site/index.html`.
- **Compact layout & navigation**:
  - Single-line top bar (`#topBar`, `z-index: 50`) combines the title, item counter, cascading multi-select filter popovers (`#albumFilter` → `#yearFilter` → `#extensionFilter`), search (`#searchInput`), page size (`#pageSize`), snapshot **History** popover (`#historyPanel`), and **Theme** dropdown (`#themeToggle`).
  - Choosing one or more albums dynamically reduces the available years and counts in `#yearFilter` (and prunes stale selections); choosing albums/years similarly scopes `#extensionFilter`.
  - Fixed floating bottom dock (`#bottomBar`) keeps pagination (`Prev`, `Page N of M`, `Next`) and an always-accessible `↑ Top` button pinned at the bottom of the viewport so users never need to scroll back up to change pages.
- **Offline themes**: Four built-in pure-CSS themes (**Light**, **Dark**, **Cyberpunk 2077**, and **Evangelion**) with zero external assets (see [THEMES.md](THEMES.md)). Defaults to **Auto (System)** via CSS `@media (prefers-color-scheme: dark)` and a live JS `matchMedia` listener; manual selections persist in `localStorage['themePreference']`.
- **Path & cache handling**: Asset URLs are computed relative to the generated HTML file (`../albums/...` for `index.html`, `../../../albums/...` for `history/<album-id>/<run-id>.html`), URL-encoded via `urllib.parse.quote`, and suffixed with `?v=<run-id>` to prevent stale browser caching.
- **Video playback safety**: Gallery cards never autoplay; clicking a card opens `<dialog id="mediaDialog">`, creates a `<video>` or `<img>` element dynamically, and pauses/unloads media on `close` or `cancel`.

---

## 6. Security & Privacy Model

### Implemented Code-Level Controls
- **No shell invocation**: All external processes (`osxphotos`, `ffmpeg`, `sips`, `/bin/cp`) are called via `subprocess.run([...])` with argument lists (`shell=False`).
- **Local-file-only `ffmpeg`**: Both `ffmpeg` calls pass `-protocol_whitelist file` before `-i`, preventing crafted QuickTime `.mov` reference movies or playlists uploaded by Shared Album participants from opening network URLs or non-file protocols.
- **Path-traversal enforcement**:
  - `validate_path_segment()` rejects path separators, `.`, and `..` on `album_id` and `run_id` across `config.py`, `snapshot.py`, and `renderer.py`.
  - `_resolve_snapshot_asset()` rejects absolute paths and verifies both lexical and symlink-resolved targets stay inside `albums/<album-id>/`.
- **XSS & offline browser isolation**:
  - All HTML text and `data-*` attributes are escaped with `html.escape(..., quote=True)`.
  - All dynamic UI elements (dialog previews, EXIF inspector, pagination state, and multi-select filter options) are built exclusively with DOM APIs (`document.createElement`, `.textContent`, `.replaceChildren()`) with zero `innerHTML` assignments.
  - Generated pages include `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' file: data:; media-src 'self' file:; style-src 'unsafe-inline'; script-src 'unsafe-inline'">`, allowing local `file://` media while blocking all external network requests.
- **Metadata delimiter safety**: `osxphotos_metadata_template.py` escapes `</` as `<\/` so comments containing `</osxphotos-metadata>` cannot truncate JSON parsing.

### Dependency & Operational Considerations
- **`osxphotos` & ExifTool (`CVE-2026-151931`)**: `osxphotos <= 0.78.3` has an argument-injection advisory in `ExifTool.run_commands()`. This tool is **not exposed in normal operation** because it uses pure-Python `--sidecar json` and never passes `--exiftool` or `--fix-orientation`. Keep `--exiftool` disabled and upgrade `osxphotos` once a patched release is published.
- **Full Disk Access (FDA)**: macOS requires FDA for the terminal running `osxphotos` to read the Photos SQLite database. Prefer granting FDA to a dedicated terminal rather than a general-purpose IDE, quit and reopen it after enabling FDA, and revoke it when not needed.
- **Local data sensitivity**: `site/` and `albums/` store plaintext photos, comments, participant names, and EXIF (including GPS coordinates if present). Keep them on encrypted local storage and never commit them to version control (`albums/`, `site/`, and `albums.json` are gitignored).

---

## 7. Developer & Testing Guide

### Local Setup
```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[test]'
```

### Running Tests & CI
The full test suite runs cross-platform (macOS and Linux; `ffmpeg` is used by the browser-video contract test) and runs automatically on pushes to `master` and pull requests via [`.github/workflows/ci.yml`](../.github/workflows/ci.yml):

```bash
.venv/bin/pytest -v
```

### Test Suite Organization
- [`tests/test_config.py`](../tests/test_config.py) — `albums.json` loading, additive `setup`, non-ASCII IDs, path-traversal rejection, interactive album discovery, multi-album `preflight` (`[WARN]` vs `[FAIL]`), `--version`, and end-to-end `backup` / `backup --all`.
- [`tests/test_read_only_adapter.py`](../tests/test_read_only_adapter.py) — `MacPhotosExportAdapter` validation, read-only `osxphotos` flags, `--report` parsing, and packaged metadata template path resolution.
- [`tests/test_snapshot.py`](../tests/test_snapshot.py) — Sidecar/EXIF extraction, Live Photo pairing, RAW/HEIC handling, `ffmpeg` `-protocol_whitelist file` contract, cross-run media deduplication, derived MP4 reuse, removal tracking, and content versioning.
- [`tests/test_renderer.py`](../tests/test_renderer.py) — Legacy and shared-media rendering, single-line topbar, fixed bottom bar, cascading multi-select filters, offline theme dropdown (`Auto`/`Light`/`Dark`/`Cyberpunk 2077`/`Evangelion`), zero external dependencies, safe dialog DOM creation, CSP presence, and path-traversal/run-ID rejection.
- [`tests/test_osxphotos_template.py`](../tests/test_osxphotos_template.py) — Metadata template rendering and `</osxphotos-metadata>` delimiter escaping.
