# Apple Shared Album Backup

Apple Shared Album Backup saves copies of a macOS Shared Album on your Mac.

This macOS iCloud Photos Shared Album backup tool downloads photos and videos, preserves comments and likes, keeps timestamped local snapshots, and creates a searchable static HTML photo timeline.

Use it to back up an Apple iCloud Shared Album locally. It supports HEIC, RAW, JPG, PNG, MOV, AVI, MP4, Live Photos, EXIF metadata, comments, likes, snapshots, and browser previews. It does not use or store an iCloud password.

## Features at a glance

- **Keeps comments and likes:** Saves Shared Album comments and reactions with the matching media.
- **No Apple password in Python:** Uses macOS Photos and `osxphotos` locally instead of asking Python to log in to iCloud.
- **Safe and read-only:** Downloads and copies local files only; it does not edit, delete, upload, or change Shared Album content.
- **Easy to browse:** Creates a searchable, offline static HTML timeline.
- **Preserves media and details:** Keeps exported photos, videos, Live Photo components, HEIC/RAW files, and available EXIF metadata.
- **Tracks dated snapshots:** Creates timestamped backup runs and records media removals so earlier snapshots remain available.

## Sample

![Synthetic sample of the timeline](docs/sample-timeline.svg)

This image is only a sample. It shows placeholder media and fake text. It does not show any real photo, person, comment, or reaction.

## What it does

- Finds a named Shared Album in macOS Photos.
- Downloads photos and videos.
- Keeps comments and likes.
- Saves original and browser-friendly media copies.
- Keeps earlier backup snapshots.
- Creates a static HTML timeline that can be opened in Safari or another browser.

## What the timeline can do

- Filter by album, year, and file type.
- Search by filename, description, comment, or liker.
- Show 100, 200, 500, or all items per page.
- Use light or dark mode.
- Open photos and videos in a dialog.
- Show exported EXIF data.
- Download the original file.

## How it works

```mermaid
flowchart TD
    iCloud[(iCloud Photos)]
    Photos["macOS Photos.app"]
    osxphotos["osxphotos --shared"]
    Export["Local export folder"]
    Sidecars["osxphotos JSON sidecars"]
    Adapter["MacPhotosExportAdapter"]
    Snapshot["Snapshot Service"]
    Media["Original media"]
    Metadata["JSON media sidecars"]
    sips["macOS sips"]
    ffmpeg["Optional ffmpeg"]
    Storage["albums/<album-id>/snapshots/<run-id>/"]
    Manifest["manifest.json"]
    Renderer["Static Timeline Renderer"]
    Index["site/index.html"]
    History["site/history/<run-id>.html"]

    iCloud -->|Mac-managed authentication| Photos
    Photos -->|Read/export album| osxphotos
    osxphotos --> Export
    osxphotos --> Sidecars
    Export --> Adapter
    Sidecars --> Adapter
    Adapter --> Snapshot
    Snapshot --> Media
    Snapshot --> Metadata
    Media --> sips
    Media --> ffmpeg
    Media --> Storage
    Metadata --> Storage
    Storage --> Manifest
    Storage --> Renderer
    Manifest --> Renderer
    Renderer --> Index
    Renderer --> History
```

The technical flow is:

1. `osxphotos` reads the Shared Album and exports local files.
2. Python creates one snapshot folder for each backup run.
3. `sips` creates JPEG previews for HEIC and RAW files.
4. `ffmpeg` creates browser MP4 copies for MOV and AVI files when available.
5. The HTML renderer creates the timeline.

## Files created

```text
albums/
  <album-id>/
    manifest.json
    snapshots/
      <run-id>/
        original media
        media JSON metadata
        browser.mp4
        preview.jpg

site/
  index.html
  history/
    <run-id>.html
```

## Requirements

- macOS
- Python 3.12 or newer
- Full Disk Access for Terminal or VS Code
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

Create an album configuration:

```bash
.venv/bin/apple-share-album-backup setup --album-name "Family"
```

## Commands

```bash
# Check macOS, tools, permissions, disk space, and album access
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
.venv/bin/apple-share-album-backup backup --album-id family
```

After a backup:

```bash
open site/index.html
```

Open `site/history/<run-id>.html` to view one older snapshot.

## Privacy and read-only behavior

The program does not receive or store Apple credentials.

It does not upload, delete, edit, like, comment on, or change anything in iCloud or macOS Photos.

## License

This project is licensed under the [MIT License](LICENSE).
