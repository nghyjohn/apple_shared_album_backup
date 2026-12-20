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
        required = {"id", "name", "export_path"}
        if not required.issubset(album):
            raise ValueError(f"album is missing fields: {sorted(required - album.keys())}")
        loaded.append({
            "id": str(album["id"]),
            "name": str(album["name"]),
            "export_path": str(Path(album["export_path"]).expanduser()),
        })
    return loaded


def create_album_setup(
    config_path: Path | str,
    album_name: str,
    *,
    album_id: str | None = None,
    export_path: Path | str | None = None,
) -> dict:
    config_path = Path(config_path).expanduser()
    album_id = album_id or re.sub(r"[^a-z0-9]+", "-", album_name.lower()).strip("-")
    if not album_id:
        raise ValueError("album ID cannot be empty")
    export_path = (
        Path(export_path).expanduser()
        if export_path
        else Path.home() / "Pictures" / "Shared Album Export" / album_name
    )
    export_path.mkdir(parents=True, exist_ok=True)
    conversation_path = export_path / "conversation.json"
    if not conversation_path.exists():
        conversation_path.write_text(
            json.dumps({"comments": {}, "reactions": {}}, indent=2),
            encoding="utf-8",
        )

    album = {
        "id": album_id,
        "name": album_name,
        "export_path": str(export_path),
    }
    config_path.write_text(
        json.dumps({"albums": [album]}, indent=2),
        encoding="utf-8",
    )
    return album
