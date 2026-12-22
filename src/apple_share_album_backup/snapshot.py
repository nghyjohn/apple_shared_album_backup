# Copyright (c) 2026 John Ng (nghyjohn)
# SPDX-License-Identifier: MIT

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone

from .config import validate_path_segment
from .icloud import MacPhotosExportAdapter


SIPS = shutil.which("sips") or "/usr/bin/sips"
RAW_EXTENSIONS = {".dng", ".cr2", ".cr3", ".nef", ".arw", ".rw2", ".orf", ".raf"}
HEIC_EXTENSIONS = {".heic", ".heif"}
_FICLONE = 0x40049409


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _clone_or_copy(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == "darwin":
        try:
            result = subprocess.run(
                ["/bin/cp", "-c", "-p", str(source), str(destination)],
                capture_output=True,
                text=True,
            )
            if result.returncode == 0 and destination.is_file():
                return
        except OSError:
            pass
        if destination.exists():
            destination.unlink()
    elif sys.platform.startswith("linux"):
        try:
            import fcntl

            with source.open("rb") as src_fh, destination.open("wb") as dst_fh:
                fcntl.ioctl(dst_fh.fileno(), _FICLONE, src_fh.fileno())
            shutil.copystat(source, destination)
            return
        except OSError:
            if destination.exists():
                destination.unlink()
    shutil.copy2(source, destination)


def _store_media_file(source: Path, media_dir: Path) -> tuple[Path, str]:
    digest = _sha256_file(source)
    primary = media_dir / source.name
    if source.resolve() == primary.resolve():
        return primary, digest
    if primary.is_file():
        if primary.stat().st_size == source.stat().st_size and _sha256_file(primary) == digest:
            return primary, digest
        versioned = media_dir / "versions" / digest[:16] / source.name
        if not (
            versioned.is_file()
            and versioned.stat().st_size == source.stat().st_size
            and _sha256_file(versioned) == digest
        ):
            _clone_or_copy(source, versioned)
        return versioned, digest
    _clone_or_copy(source, primary)
    return primary, digest


def _relative_to_snapshot(target: Path, snapshot_dir: Path) -> str:
    return os.path.relpath(target, start=snapshot_dir).replace(os.sep, "/")


def generate_browser_video(
    video_path: Path | str,
    runner=subprocess.run,
    *,
    output_dir: Path | str | None = None,
) -> str:
    video_path = Path(video_path)
    browser_name = f"{video_path.stem}.browser.mp4"
    target_dir = Path(output_dir) if output_dir is not None else video_path.parent
    browser_path = target_dir / browser_name
    if browser_path.is_file() and browser_path.stat().st_size > 0:
        return browser_name

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return ""

    target_dir.mkdir(parents=True, exist_ok=True)
    command = [
        ffmpeg,
        "-y",
        "-loglevel",
        "error",
        "-protocol_whitelist",
        "file",
        "-i",
        str(video_path),
        "-map",
        "0:v:0",
        "-map",
        "0:a:0?",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        str(browser_path),
    ]
    try:
        result = runner(command)
    except (OSError, subprocess.SubprocessError):
        if output_dir is not None and target_dir.is_dir() and not any(target_dir.iterdir()):
            target_dir.rmdir()
        return ""
    if result.returncode == 0 and browser_path.is_file():
        return browser_name
    if output_dir is not None and target_dir.is_dir() and not any(target_dir.iterdir()):
        target_dir.rmdir()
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
        album_id = validate_path_segment(album_id, "album ID")
        run_id = validate_path_segment(run_id, "run ID")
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
        active_media: set[str] | list[str] | None = None,
        runner=subprocess.run,
    ) -> dict:
        album_id = validate_path_segment(album_id, "album ID")
        run_id = validate_path_segment(run_id, "run ID")
        export_root = Path(export_root)
        validation = MacPhotosExportAdapter(export_root).validate_export()
        conversation_path = export_root / "conversation.json"
        sidecar_paths = sorted(
            path for path in export_root.glob("*.json")
            if not path.name.startswith(".")
        )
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
                    match = re.search(
                        r"<osxphotos-metadata>(.*?)</osxphotos-metadata>",
                        str(text),
                        re.DOTALL,
                    )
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

        active_set = set(active_media) if active_media is not None else None
        media = []
        for filename in validation["media"]:
            path = export_root / filename
            if (
                path.suffix.lower() in {"", ".json"}
                or path.name.startswith(".")
                or filename.endswith((".browser.mp4", ".preview.jpg"))
            ):
                continue
            if active_set is not None and filename not in active_set:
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
                "media_path": "",
                "sha256": "",
                "preview": "",
                "browser": "",
            })

        album_dir = self.backup_root / "albums" / album_id
        media_dir = album_dir / "media"
        derived_root = album_dir / "derived"
        snapshot_dir = album_dir / "snapshots" / run_id
        media_dir.mkdir(parents=True, exist_ok=True)
        snapshot_dir.mkdir(parents=True, exist_ok=True)

        for media_item in media:
            for component in media_item["components"]:
                stored_path, digest = _store_media_file(export_root / component, media_dir)
                media_item["sha256"] = digest
                media_item["media_path"] = _relative_to_snapshot(stored_path, snapshot_dir)
                derived_dir = derived_root / digest[:16]
                suffix = stored_path.suffix.lower()

                if suffix in {".mov", ".avi"}:
                    browser_name = generate_browser_video(
                        stored_path,
                        runner=runner,
                        output_dir=derived_dir,
                    )
                    if browser_name:
                        browser_path = derived_dir / browser_name
                        media_item["browser"] = _relative_to_snapshot(browser_path, snapshot_dir)
                        preview_name = f"{stored_path.stem}.preview.jpg"
                        preview_path = derived_dir / preview_name
                        if preview_path.is_file() and preview_path.stat().st_size > 0:
                            media_item["preview"] = _relative_to_snapshot(preview_path, snapshot_dir)
                        else:
                            ffmpeg = shutil.which("ffmpeg")
                            if ffmpeg:
                                try:
                                    derived_dir.mkdir(parents=True, exist_ok=True)
                                    result = subprocess.run(
                                        [
                                            ffmpeg,
                                            "-y",
                                            "-loglevel",
                                            "error",
                                            "-protocol_whitelist",
                                            "file",
                                            "-i",
                                            str(browser_path),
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
                                        media_item["preview"] = _relative_to_snapshot(preview_path, snapshot_dir)
                                except (OSError, subprocess.SubprocessError):
                                    pass
                elif suffix in RAW_EXTENSIONS or suffix in HEIC_EXTENSIONS:
                    preview_name = f"{stored_path.stem}.preview.jpg"
                    preview_path = derived_dir / preview_name
                    if preview_path.is_file() and preview_path.stat().st_size > 0:
                        media_item["preview"] = _relative_to_snapshot(preview_path, snapshot_dir)
                    else:
                        try:
                            derived_dir.mkdir(parents=True, exist_ok=True)
                            result = subprocess.run(
                                [SIPS, "-s", "format", "jpeg", str(stored_path), "--out", str(preview_path)],
                                capture_output=True,
                                text=True,
                            )
                            if result.returncode == 0 and preview_path.is_file():
                                media_item["preview"] = _relative_to_snapshot(preview_path, snapshot_dir)
                            elif derived_dir.is_dir() and not any(derived_dir.iterdir()):
                                derived_dir.rmdir()
                        except FileNotFoundError:
                            if derived_dir.is_dir() and not any(derived_dir.iterdir()):
                                derived_dir.rmdir()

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
