# Copyright (c) 2026 John Ng (nghyjohn)
# SPDX-License-Identifier: MIT

import hashlib
import json
import re
from pathlib import Path


_SAFE_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._-]+$")


def validate_path_segment(value: str, label: str = "album ID") -> str:
    cleaned = str(value).strip()
    if not cleaned or cleaned in {".", ".."} or not _SAFE_SEGMENT_RE.fullmatch(cleaned):
        raise ValueError(
            f"{label} must contain only letters, digits, '.', '_', or '-' and cannot be '.' or '..'"
        )
    return cleaned


def slugify_album_id(album_name: str) -> str:
    cleaned = album_name.strip()
    if not cleaned:
        raise ValueError("album ID cannot be empty")
    slug = re.sub(r"[^a-z0-9]+", "-", cleaned.lower()).strip("-")
    if slug:
        return slug
    digest = hashlib.sha256(cleaned.encode("utf-8")).hexdigest()[:8]
    return f"album-{digest}"


def load_albums(config_path: Path | str) -> list[dict]:
    path = Path(config_path).expanduser()
    data = json.loads(path.read_text(encoding="utf-8"))
    albums = data.get("albums")
    if not isinstance(albums, list):
        raise ValueError("albums.json must contain an 'albums' list")

    loaded = []
    for album in albums:
        if not isinstance(album, dict):
            raise ValueError("each album must be an object")
        required = {"id", "name"}
        if not required.issubset(album):
            raise ValueError(f"album is missing fields: {sorted(required - album.keys())}")
        raw_export_path = album.get("export_path")
        loaded.append({
            "id": validate_path_segment(album["id"], "album ID"),
            "name": str(album["name"]),
            "export_path": str(Path(raw_export_path).expanduser()) if raw_export_path else None,
        })
    return loaded


def create_album_setup(
    config_path: Path | str,
    album_name: str,
    *,
    album_id: str | None = None,
    export_path: Path | str | None = None,
    backup_root: Path | str = ".",
) -> dict:
    config_path = Path(config_path).expanduser()
    resolved_id = (
        validate_path_segment(album_id, "album ID")
        if album_id is not None
        else slugify_album_id(album_name)
    )

    album_entry: dict[str, str] = {
        "id": resolved_id,
        "name": album_name,
    }
    if export_path:
        resolved_export = Path(export_path).expanduser()
        resolved_export.mkdir(parents=True, exist_ok=True)
        conversation_path = resolved_export / "conversation.json"
        if not conversation_path.exists():
            conversation_path.write_text(
                json.dumps({"comments": {}, "reactions": {}}, indent=2),
                encoding="utf-8",
            )
        album_entry["export_path"] = str(resolved_export)
        created_dir = resolved_export
    else:
        created_dir = Path(backup_root).expanduser() / "albums" / resolved_id / "media"
        created_dir.mkdir(parents=True, exist_ok=True)

    existing_albums: list[dict] = []
    if config_path.is_file():
        data = json.loads(config_path.read_text(encoding="utf-8"))
        raw_albums = data.get("albums")
        if not isinstance(raw_albums, list):
            raise ValueError("albums.json must contain an 'albums' list")
        existing_albums = [dict(item) for item in raw_albums if isinstance(item, dict)]

    updated = False
    for index, item in enumerate(existing_albums):
        if str(item.get("id")) == resolved_id:
            existing_albums[index] = album_entry
            updated = True
            break
    if not updated:
        existing_albums.append(album_entry)

    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(
        json.dumps({"albums": existing_albums}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return {
        "id": resolved_id,
        "name": album_name,
        "export_path": album_entry.get("export_path"),
        "media_path": str(created_dir),
    }
