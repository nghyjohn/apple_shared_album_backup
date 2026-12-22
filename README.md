# Apple Shared Album Backup

Apple Shared Album Backup saves copies of a macOS Shared Album on your Mac.

This macOS iCloud Photos Shared Album backup tool downloads photos and videos, preserves comments and likes, keeps timestamped local snapshots, and creates a searchable static HTML photo timeline.

Use it to back up an Apple iCloud Shared Album locally. It supports HEIC, RAW, JPG, PNG, MOV, AVI, MP4, Live Photos, EXIF metadata, comments, likes, snapshots, and browser previews. It does not use or store an iCloud password.

## Features at a glance

- **Comments and likes** — Keeps reactions and messages with the matching media.
- **No Apple password** — Uses macOS Photos and `osxphotos` locally; Python never logs in to iCloud.
- **Read-only backup** — Downloads copies only and never changes Shared Album content.
- **Offline timeline** — Creates a searchable HTML gallery that works locally.
- **Original media and details** — Keeps photos, videos, Live Photo components, HEIC/RAW files, and available EXIF metadata.
- **Deduplicated storage** — Stores each photo/video once in a shared media store and caches previews/MP4s across runs with no separate staging folder.
- **Dated snapshots** — Keeps timestamped backup runs and records removed media.

## Sample

![Synthetic sample of the timeline (Light theme)](docs/sample-timeline.svg)

This image is only a sample (shown in the **Light** theme). It shows placeholder media and fake text. It does not show any real photo, person, comment, or reaction.

See previews of all built-in offline themes (**Light**, **Dark**, **Cyberpunk 2077**, and **Evangelion**) in [Theme Previews](docs/THEMES.md).

## What it does

- Finds a named Shared Album in macOS Photos.
- Downloads photos and videos.
- Keeps comments and likes.
- Saves original and browser-friendly media copies.
- Keeps earlier backup snapshots.
- Creates a static HTML timeline that can be opened in Safari or another browser.

## What the timeline can do

- Compact single-line top bar that reserves screen space for browsing photos and videos.
- Multi-select cascading filters for **Albums**, **Years**, and **Types** (selecting albums automatically narrows available years and file types).
- Search by filename, description, comment, or liker.
- Show 100, 200, 500, or all items per page, with a fixed bottom navigation dock for page jumping and **↑ Top**.
- Collapsible **History** popover to jump to earlier album snapshots.
- Offline **Theme** dropdown defaulting to **Auto (System)** with **Light**, **Dark**, **Cyberpunk 2077**, and **Evangelion** modes ([see all theme previews](docs/THEMES.md)).
- Open photos and videos in a lightbox dialog, inspect exported EXIF data, and download the original file.

## How it works

```mermaid
flowchart TD
    iCloud[(iCloud Photos)]
    Photos["macOS Photos.app"]
    osxphotos["osxphotos --shared --update --report"]
    Media["albums/<album-id>/media/ (single shared media store)"]
    Sidecars["osxphotos JSON sidecars"]
    Adapter["MacPhotosExportAdapter"]
    Snapshot["Snapshot Service"]
    sips["macOS sips"]
    ffmpeg["Optional ffmpeg"]
    Derived["albums/<album-id>/derived/<sha256-prefix>/ (cached previews & MP4s)"]
    Storage["albums/<album-id>/snapshots/<run-id>/ (JSON metadata only)"]
    Manifest["manifest.json"]
    Renderer["Static Timeline Renderer"]
    Index["site/index.html"]
    History["site/history/<album-id>/<run-id>.html"]

    iCloud -->|Mac-managed authentication| Photos
    Photos -->|Incremental export| osxphotos
    osxphotos --> Media
    osxphotos --> Sidecars
    Media --> Adapter
    Sidecars --> Adapter
    Adapter --> Snapshot
    Media --> sips
    Media --> ffmpeg
    sips --> Derived
    ffmpeg --> Derived
    Snapshot --> Storage
    Snapshot --> Manifest
    Media --> Renderer
    Derived --> Renderer
    Storage --> Renderer
    Manifest --> Renderer
    Renderer --> Index
    Renderer --> History
```

The technical flow is:

1. `osxphotos` incrementally exports new or updated Shared Album files directly into `albums/<album-id>/media/` (no separate temporary export folder is needed) and writes a temporary export report used to track removals.
2. `sips` creates JPEG previews for HEIC and RAW files once in `albums/<album-id>/derived/<sha256-prefix>/` and reuses them on later runs.
3. `ffmpeg` creates browser MP4 copies (with AAC audio preserved) for MOV and AVI files once in `albums/<album-id>/derived/<sha256-prefix>/` when available and reuses them on later runs.
4. Python writes lightweight JSON metadata (`manifest.json` and per-item sidecars) into `albums/<album-id>/snapshots/<run-id>/` pointing to the shared media store, while retaining removed media locally for earlier snapshots.
5. The HTML renderer creates the timeline with a collapsible snapshot history panel and removal notices.

For a deeper technical walkthrough—including module responsibilities, JSON schemas, deduplication mechanics, security controls, and testing—see [Architecture & Technical Documentation](docs/ARCHITECTURE.md) and the [Glossary](GLOSSARY.md).

## Files created

All files are created inside the same working root directory by default:

```text
albums.json
albums/
  <album-id>/
    manifest.json
    media/
      .osxphotos_export.db
      original media (stored once across all runs)
      versions/<sha256-prefix>/ (only if a filename's bytes ever change)
    derived/
      <sha256-prefix>/
        <name>.browser.mp4
        <name>.preview.jpg
    snapshots/
      <run-id>/
        manifest.json
        media JSON metadata

site/
  index.html
  history/
    <album-id>/
      <run-id>.html
```

## Requirements

- macOS
- Python 3.12 or newer
- Full Disk Access for Terminal or VS Code (quit and reopen the app after enabling it so macOS applies the permission)
- macOS Photos
- `osxphotos`
- `sips`, included with macOS
- `ffmpeg`, optional

Python packages:

- `osxphotos==0.78.3`
- `pytest==9.2.0` for tests

## Setup

Create a Python environment and install the project:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[test]'
```

Create or add an album configuration (running `setup` again adds to `albums.json` without overwriting earlier albums; omit `--album-name` to pick from detected Shared Albums):

```bash
.venv/bin/apple-share-album-backup setup --album-name "Family"
```

## Commands

```bash
# Check macOS, tools, permissions, disk space, and all configured albums
# (optional tools such as ffmpeg report [WARN] instead of failing)
.venv/bin/apple-share-album-backup preflight

# Export, save the snapshot, and create the HTML timeline
.venv/bin/apple-share-album-backup backup

# Recreate HTML from existing snapshots
.venv/bin/apple-share-album-backup render

# Remove the generated site folder
.venv/bin/apple-share-album-backup clean
```

For multiple albums:

```bash
# Back up one album
.venv/bin/apple-share-album-backup backup --album-id family

# Back up all configured albums
.venv/bin/apple-share-album-backup backup --all
```

After a backup:

```bash
open site/index.html
```

Use the **Snapshot history** panel in `site/index.html` or open `site/history/<album-id>/<run-id>.html` directly to view an older snapshot.

### Upgrading from an earlier `albums.json`

If your existing `albums.json` includes an `"export_path"` pointing to `~/Pictures/Shared Album Export/<Album>`:

1. Remove `"export_path"` from that entry in `albums.json`.
2. Optionally move the contents of `~/Pictures/Shared Album Export/<Album>/` (including `.osxphotos_export.db`) into `albums/<album-id>/media/` so the next backup skips re-exporting already-downloaded media, then remove the old staging folder.

## Privacy and read-only behavior

The program does not receive or store Apple credentials.

It does not upload, delete, edit, like, comment on, or change anything in iCloud or macOS Photos.

## License

Copyright (c) 2026 John Ng (`nghyjohn`). Licensed under the [MIT License](LICENSE).
