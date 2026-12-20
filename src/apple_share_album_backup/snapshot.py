import json
from pathlib import Path
import shutil
import subprocess
from datetime import datetime, timezone
import re

from .icloud import MacPhotosExportAdapter


SIPS = shutil.which("sips") or "/usr/bin/sips"


def generate_browser_video(video_path: Path | str, runner=subprocess.run) -> str:
    video_path = Path(video_path)
    browser_name = f"{video_path.stem}.browser.mp4"
    browser_path = video_path.with_name(browser_name)
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return ""

    command = [
        ffmpeg,
        "-y",
        "-loglevel",
        "error",
        "-i",
        str(video_path),
        "-map",
        "0:v:0",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        "-an",
        str(browser_path),
    ]
    try:
        result = runner(command)
    except (OSError, subprocess.SubprocessError):
        return ""
    if result.returncode == 0 and browser_path.is_file():
        return browser_name
    return ""


class SnapshotService:
    def __init__(self, backup_root: Path | str):
        self.backup_root = Path(backup_root)

    def create(
        self,
        *,
        album_id: str,
        album_name: str,
        run_id: str,
        media: list[dict],
        previous_media: list[dict],
        comments: dict[str, list[dict]],
        reactions: dict[str, list[dict]],
    ) -> dict:
        snapshot_dir = self.backup_root / "albums" / album_id / "snapshots" / run_id
        snapshot_dir.mkdir(parents=True, exist_ok=True)

        media_ids = {item["id"] for item in media}
        previous_ids = {item["id"] for item in previous_media}
        removals = sorted(previous_ids - media_ids)

        for item in media:
            media_id = item["id"]
            sidecar = {
                **item,
                "comments": comments.get(media_id, []),
                "reactions": reactions.get(media_id, []),
                "removed": False,
            }
            (snapshot_dir / f"{media_id}.json").write_text(
                json.dumps(sidecar, indent=2),
                encoding="utf-8",
            )

        manifest = {
            "schema": 1,
            "album_id": album_id,
            "album_name": album_name,
            "run_id": run_id,
            "status": "complete",
            "media_count": len(media),
            "media": media,
            "removals": removals,
        }
        (snapshot_dir / "manifest.json").write_text(
            json.dumps(manifest, indent=2),
            encoding="utf-8",
        )
        latest = self.backup_root / "albums" / album_id / "manifest.json"
        latest.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        return manifest

    def import_export(
        self,
        *,
        album_id: str,
        album_name: str,
        run_id: str,
        export_root: Path | str,
        previous_media: list[dict],
    ) -> dict:
        export_root = Path(export_root)
        validation = MacPhotosExportAdapter(export_root).validate_export()
        conversation_path = export_root / "conversation.json"
        sidecar_paths = sorted(export_root.glob("*.json"))
        osxphotos_sidecar_paths = [
            path for path in sidecar_paths
            if path.name != "conversation.json"
        ]
        if osxphotos_sidecar_paths:
            comments = {}
            reactions = {}
            descriptions = {}
            dates = {}
            for sidecar_path in osxphotos_sidecar_paths:
                try:
                    sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
                    if isinstance(sidecar, list):
                        sidecar = sidecar[0] if sidecar else {}
                    source = sidecar.get("SourceFile") or sidecar.get("File:FileName")
                    if not source:
                        continue
                    media_id = Path(str(source)).stem
                    full_id = str(source)
                    text = (
                        sidecar.get("EXIF:ImageDescription")
                        or sidecar.get("XMP:Description")
                        or sidecar.get("IPTC:Caption-Abstract")
                        or ""
                    )
                    match = re.search(r"<osxphotos-metadata>(.*?)</osxphotos-metadata>", str(text))
                    if not match:
                        continue
                    metadata = json.loads(match.group(1))
                    comments[media_id] = metadata.get("comments", [])
                    reactions[media_id] = [
                        {"user_name": like.get("user_name")}
                        for like in metadata.get("likes", [])
                        if isinstance(like, dict)
                    ]
                    comments[full_id] = metadata.get("comments", [])
                    reactions[full_id] = reactions[media_id]
                    descriptions[media_id] = metadata.get("description", "")
                    descriptions[full_id] = metadata.get("description", "")

                    date_text = (
                        sidecar.get("EXIF:DateTimeOriginal")
                        or sidecar.get("EXIF:CreateDate")
                        or sidecar.get("IPTC:DateCreated")
                        or ""
                    )
                    if date_text:
                        try:
                            parsed = datetime.strptime(
                                str(date_text).strip(),
                                "%Y:%m:%d %H:%M:%S",
                            )
                            dates[media_id] = parsed.replace(tzinfo=timezone.utc).isoformat()
                            dates[full_id] = dates[media_id]
                        except ValueError:
                            pass
                except (json.JSONDecodeError, IndexError, KeyError, TypeError):
                    continue
        elif conversation_path.is_file():
            conversation = json.loads(conversation_path.read_text(encoding="utf-8"))
            comments = conversation.get("comments", {})
            reactions = conversation.get("reactions", {})
            descriptions = {}
            dates = {}
        else:
            comments = {}
            reactions = {}
            descriptions = {}
            dates = {}
        exif = {}
        for sidecar_path in osxphotos_sidecar_paths:
            try:
                sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
                if isinstance(sidecar, list):
                    sidecar = sidecar[0] if sidecar else {}
                source = sidecar.get("SourceFile") or sidecar.get("File:FileName")
                if not source:
                    continue
                exif[str(source)] = {
                    key: value
                    for key, value in sidecar.items()
                    if key.startswith("EXIF:")
                    or key.startswith("File:")
                }
                exif[Path(str(source)).stem] = exif[str(source)]
            except (json.JSONDecodeError, IndexError, KeyError, TypeError):
                continue

        media = []
        for filename in validation["media"]:
            path = export_root / filename
            if path.suffix.lower() in {"", ".json"} or path.name.startswith("."):
                continue
            stem = path.stem
            comments.setdefault(filename, comments.get(stem, []))
            reactions.setdefault(filename, reactions.get(stem, []))
            descriptions.setdefault(filename, descriptions.get(stem, ""))
            media.append({
                "id": filename,
                "filename": filename,
                "uploaded_at": (
                    dates.get(filename)
                    or dates.get(stem)
                    or datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
                ),
                "components": [filename],
                "description": descriptions.get(filename) or descriptions.get(stem) or "",
                "exif": exif.get(filename) or exif.get(stem) or {},
                "preview": "",
                "browser": "",
            })

        snapshot_dir = self.backup_root / "albums" / album_id / "snapshots" / run_id
        snapshot_dir.mkdir(parents=True, exist_ok=True)
        for media_item in media:
            for component in media_item["components"]:
                shutil.copy2(export_root / component, snapshot_dir / component)
                raw_path = snapshot_dir / component
                if raw_path.suffix.lower() in {".mov", ".avi"}:
                    browser_name = generate_browser_video(raw_path)
                    if browser_name:
                        media_item["browser"] = browser_name
                        preview_name = f"{raw_path.stem}.preview.jpg"
                        preview_path = snapshot_dir / preview_name
                        ffmpeg = shutil.which("ffmpeg")
                        if ffmpeg:
                            try:
                                poster_source = snapshot_dir / browser_name
                                result = subprocess.run(
                                    [
                                        ffmpeg,
                                        "-y",
                                        "-loglevel",
                                        "error",
                                        "-i",
                                        str(poster_source),
                                        "-ss",
                                        "1",
                                        "-frames:v",
                                        "1",
                                        "-pix_fmt",
                                        "yuvj420p",
                                        str(preview_path),
                                    ],
                                    capture_output=True,
                                    text=True,
                                )
                                if result.returncode == 0 and preview_path.is_file():
                                    media_item["preview"] = preview_name
                            except (OSError, subprocess.SubprocessError):
                                pass
                if raw_path.suffix.lower() in {".dng", ".cr2", ".cr3", ".nef", ".arw", ".rw2", ".orf", ".raf"}:
                    preview_name = f"{raw_path.stem}.preview.jpg"
                    preview_path = snapshot_dir / preview_name
                    try:
                        result = subprocess.run(
                            [SIPS, "-s", "format", "jpeg", str(raw_path), "--out", str(preview_path)],
                            capture_output=True,
                            text=True,
                        )
                        if result.returncode == 0 and preview_path.is_file():
                            media_item["preview"] = preview_name
                    except FileNotFoundError:
                        pass
                if raw_path.suffix.lower() in {".heic", ".heif"}:
                    preview_name = f"{raw_path.stem}.preview.jpg"
                    preview_path = snapshot_dir / preview_name
                    try:
                        result = subprocess.run(
                            [SIPS, "-s", "format", "jpeg", str(raw_path), "--out", str(preview_path)],
                            capture_output=True,
                            text=True,
                        )
                        if result.returncode == 0 and preview_path.is_file():
                            media_item["preview"] = preview_name
                    except FileNotFoundError:
                        pass

        for media_item in media:
            if media_item["filename"].lower().endswith((".mov", ".mp4", ".m4v", ".avi")):
                stem = Path(media_item["filename"]).stem
                for candidate in media:
                    candidate_name = candidate["filename"]
                    if (
                        Path(candidate_name).stem == stem
                        and candidate_name.lower().endswith((".jpg", ".jpeg", ".heic", ".heif", ".png"))
                        and candidate.get("preview")
                    ):
                        media_item["preview"] = candidate["preview"]
                        break

        normalized_comments = (
            comments
            if isinstance(comments, dict)
            else {
                item["media_id"]: [item]
                for item in comments
                if isinstance(item, dict) and item.get("media_id")
            }
        )
        normalized_reactions = (
            reactions
            if isinstance(reactions, dict)
            else {
                item["media_id"]: [item]
                for item in reactions
                if isinstance(item, dict) and item.get("media_id")
            }
        )

        manifest = self.create(
            album_id=album_id,
            album_name=album_name,
            run_id=run_id,
            media=media,
            previous_media=previous_media,
            comments=normalized_comments,
            reactions=normalized_reactions,
        )
        return manifest
