import json
import re
from pathlib import Path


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
            "id": str(album["id"]),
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
    album_id = album_id or re.sub(r"[^a-z0-9]+", "-", album_name.lower()).strip("-")
    if not album_id:
        raise ValueError("album ID cannot be empty")

    album_entry: dict[str, str] = {
        "id": album_id,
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
        created_dir = Path(backup_root).expanduser() / "albums" / album_id / "media"
        created_dir.mkdir(parents=True, exist_ok=True)

    config_path.write_text(
        json.dumps({"albums": [album_entry]}, indent=2),
        encoding="utf-8",
    )
    return {
        "id": album_id,
        "name": album_name,
        "export_path": album_entry.get("export_path"),
        "media_path": str(created_dir),
    }
