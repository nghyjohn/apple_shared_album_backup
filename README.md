# Apple Shared Album Backup

Apple Shared Album Backup creates immutable local snapshots of macOS Photos Shared Albums and renders a searchable, filterable static timeline.

The project is Mac-first. macOS Photos owns iCloud authentication and `osxphotos` exports Shared Album media locally. Python never receives Apple credentials, directly authenticates to iCloud, or writes to the Photos library.

## Features

- Exports every Shared Album media file, including photos, videos, Live Photo components, HEIC/HEIF, and RAW formats.
- Preserves media in timestamped immutable snapshot folders.
- Imports descriptions, comments, and likes from `osxphotos` JSON sidecars.
- Generates HEIC/RAW JPEG previews with macOS `sips`.
- Converts MOV/AVI files to browser-compatible H.264 MP4 when `ffmpeg` is available.
- Builds static `index.html` and historical snapshot pages.
- Combines the latest snapshot from all configured albums.
- Filters by album, year, and file extension.
- Searches filenames, descriptions, comments, and likers.
- Supports 100/200/500/all pagination and light/dark themes.
- Opens media, EXIF, comments, and likes in an in-page dialog.
- Keeps original MOV and RAW files available for download.

## Architecture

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

## Data layout

```text
albums/
  <album-id>/
    manifest.json
    snapshots/
      <run-id>/
        <media-file>
        <media-file>.json
        <media-file>.browser.mp4
        <media-file>.preview.jpg
        manifest.json

site/
  index.html
  history/
    <run-id>.html
```

An item absent from a later snapshot is retained in earlier snapshots and recorded as removed in the later manifest.

## Dependencies

### Python

- Python 3.12 or newer
- `osxphotos==0.78.3`
- `pytest==9.2.0` for tests

### macOS tools

- macOS Photos.app
- Full Disk Access for Terminal or VS Code
- `/usr/bin/sips` for HEIC/RAW JPEG previews
- Optional `ffmpeg` for MOV/AVI H.264 browser renditions and posters

The project uses no iCloud login library and stores no Apple credentials.

## Setup

Install the project and test dependencies:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[test]'
```

Create the configuration and export folder:

```bash
.venv/bin/apple-share-album-backup setup --album-name "Family"
```

This creates `albums.json`, the export directory, and `conversation.json`.

## Commands

```bash
# Export, snapshot, generate previews/renditions, and render HTML
.venv/bin/apple-share-album-backup backup

# Diagnose macOS permissions, tools, configuration, and album access
.venv/bin/apple-share-album-backup preflight

# Render existing snapshots without exporting again
.venv/bin/apple-share-album-backup render --backup-root . --render-root site

# Remove the generated static site
.venv/bin/apple-share-album-backup clean
```

Before `backup` exports anything, it runs preflight diagnostics for the operating system, osxphotos, sips, configuration, Photos library, export directory, free disk space, and selected Shared Album. `ffmpeg` is optional and reported separately.

For multiple albums, select one by local album ID:

```bash
.venv/bin/apple-share-album-backup backup --album-id family
```

After backup or render completes:

```bash
open site/index.html
```

Open `site/history/<run-id>.html` to view one specific snapshot.

## Timeline behavior

- `site/index.html` combines the latest snapshot of every configured album.
- Filenames appear above media dates.
- Filename, description, comments, and likers are searchable.
- Image cards open the in-page media dialog.
- HEIC cards use generated JPEG previews.
- RAW cards use generated JPEG previews when conversion succeeds.
- MOV/AVI cards use H.264 browser renditions when `ffmpeg` creates them.
- The dialog provides EXIF metadata and a link to the original media.
- Clicking outside the dialog or closing it releases loaded media sources.

## macOS permissions

Grant **Full Disk Access** to the app launching the command:

`System Settings -> Privacy & Security -> Full Disk Access`

Also grant Photos automation access if macOS prompts for it.

## Read-only guarantee

The project does not:

- Authenticate or send Apple credentials from Python.
- Upload, delete, modify, favorite, keyword-tag, comment on, or react to iCloud media.
- Modify Photos albums or account settings.

It reads the local Photos library through `osxphotos`, writes only local export/snapshot/site files, and displays local backups.
