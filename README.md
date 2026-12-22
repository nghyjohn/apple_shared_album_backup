# Apple Shared Album Backup

[![CI](https://github.com/nghyjohn/apple_shared_album_backup/actions/workflows/ci.yml/badge.svg)](https://github.com/nghyjohn/apple_shared_album_backup/actions/workflows/ci.yml)
![macOS](https://img.shields.io/badge/platform-macOS-black)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![Offline HTML](https://img.shields.io/badge/timeline-100%25%20offline-06b6d4)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**Apple Shared Album Backup** backs up macOS iCloud Photos Shared Albums locally without an Apple ID password—preserving original photos, videos, Live Photos, **comments, likes, EXIF metadata**, and timestamped snapshots in a **deduplicated, 100% offline HTML photo timeline**.

It supports HEIC, RAW (DNG/CR2/CR3/NEF/ARW/etc.), JPG, PNG, MOV, AVI, MP4, Live Photos, EXIF metadata, comments, likes, point-in-time snapshots, and browser previews. It never asks for or stores an iCloud password.

## Contents

- [Why use this](#why-use-this)
- [Features at a glance](#features-at-a-glance)
- [Sample](#sample) · [All Theme Previews](docs/THEMES.md)
- [What the timeline can do](#what-the-timeline-can-do)
- [How it works](#how-it-works) · [Architecture & Tech Docs](docs/ARCHITECTURE.md) · [Glossary](GLOSSARY.md)
- [Files created](#files-created)
- [Requirements](#requirements)
- [Setup](#setup)
- [Commands](#commands)
- [FAQ](#faq)
- [Privacy and read-only behavior](#privacy-and-read-only-behavior)
- [License](#license)

## Why use this

Standard Apple Photos exports lose Shared Album **comments and likes**, and if an album owner deletes a Shared Album or removes photos, everyone else loses access to them.

Apple Shared Album Backup solves this on macOS by:
- **Exporting iCloud Shared Album photos and videos together with comments and likes** so family and baby album conversations stay attached to every photo.
- **Preserving removed items automatically** through point-in-time snapshots—if someone deletes a photo from the Shared Album later, your local copy stays intact in earlier snapshots.
- **Avoiding Apple ID logins or 2FA scraping** by reading your local macOS Photos library in read-only mode via `osxphotos`.
- **Saving disk space** with incremental exports and a single deduplicated media store instead of duplicating every photo on every backup run.
- **Generating a self-contained offline HTML viewer** you can open directly in Safari or any browser with zero server, zero internet connection, and zero external CSS/JS dependencies.

## Features at a glance

- **Comments and likes** — Keeps reactions and messages with the matching media.
- **No Apple password** — Uses macOS Photos and `osxphotos` locally; Python never logs in to iCloud.
- **Read-only backup** — Downloads copies only and never changes Shared Album content.
- **Offline timeline** — Creates a searchable, multi-theme static HTML gallery that works locally over `file://`.
- **Original media and details** — Keeps photos, videos, Live Photo components, HEIC/RAW files, and available EXIF metadata.
- **Deduplicated storage** — Stores each photo/video once in a shared media store and caches previews/MP4s across runs with no separate staging folder.
- **Dated snapshots** — Keeps timestamped backup runs and records removed media.

## Sample

![Synthetic sample of the timeline (Light theme)](docs/sample-timeline.svg)

This image is only a sample (shown in the **Light** theme). It shows placeholder media and fake text. It does not show any real photo, person, comment, or reaction.

See previews of all built-in offline themes (**Light**, **Dark**, **Cyberpunk 2077**, and **Evangelion**) in [Theme Previews](docs/THEMES.md).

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
5. The HTML renderer creates the timeline with a collapsible snapshot history popover and removal notices.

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
- `ffmpeg`, optional (recommended for browser-playable `.mov` / `.avi` videos with audio)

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
# Check installed version
.venv/bin/apple-share-album-backup --version

# Check macOS, tools, permissions, disk space, and all configured albums
# (optional tools such as ffmpeg report [WARN] instead of failing)
.venv/bin/apple-share-album-backup preflight

# Export, save the snapshot, and create the HTML timeline
.venv/bin/apple-share-album-backup backup

# Recreate HTML from existing snapshots (no re-export needed)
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

Use the **History** dropdown in `site/index.html` or open `site/history/<album-id>/<run-id>.html` directly to view an older snapshot.

### Upgrading from an earlier `albums.json`

If your existing `albums.json` includes an `"export_path"` pointing to `~/Pictures/Shared Album Export/<Album>`:

1. Remove `"export_path"` from that entry in `albums.json`.
2. Optionally move the contents of `~/Pictures/Shared Album Export/<Album>/` (including `.osxphotos_export.db`) into `albums/<album-id>/media/` so the next backup skips re-exporting already-downloaded media, then remove the old staging folder.

## FAQ

- **Does this tool need my Apple ID password or 2FA code?**
  No. macOS Photos handles iCloud sync natively; this tool only reads your local Photos library through `osxphotos`.
- **Why does macOS require Full Disk Access?**
  Shared Album comments, likes, and metadata live inside `Photos Library.photoslibrary/database/Photos.sqlite`, which macOS protects behind TCC Full Disk Access. Grant Full Disk Access to Terminal (or VS Code), then quit (`⌘Q`) and reopen it before running `preflight` or `backup`.
- **What happens if someone removes a photo from the Shared Album?**
  Your next backup records the filename in `removals` (shown in a banner on the timeline) while keeping the original file in `albums/<album-id>/media/` so older snapshot pages under `site/history/` continue displaying it.
- **Can I browse the backup completely offline?**
  Yes. `site/index.html` and all history pages use pure inline CSS and JS with a strict `Content-Security-Policy: default-src 'none'` header—no internet access or local web server is required.
- **How do I refresh the HTML UI after updating this repo?**
  Run `.venv/bin/apple-share-album-backup render`. It regenerates `site/` from your existing local snapshots in seconds without re-exporting from Photos.

## Privacy and read-only behavior

The program does not receive or store Apple credentials.

It does not upload, delete, edit, like, comment on, or change anything in iCloud or macOS Photos.

## License

Copyright (c) 2026 John Ng (`nghyjohn`). Licensed under the [MIT License](LICENSE).
