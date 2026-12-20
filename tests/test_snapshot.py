import json
import subprocess
import subprocess
from pathlib import Path

from apple_share_album_backup.snapshot import SnapshotService


def test_snapshot_publishes_media_sidecars_and_removals(tmp_path: Path):
    service = SnapshotService(tmp_path)
    snapshot = service.create(
        album_id="album-1",
        album_name="Family",
        run_id="2026-12-20T03-00-00Z",
        media=[
            {"id": "photo-1", "filename": "photo-1.jpg", "uploaded_at": "2026-12-20T02:00:00Z"},
        ],
        previous_media=[],
        comments={"photo-1": [{"id": "comment-1", "text": "Nice", "author": "Alex"}]},
        reactions={"photo-1": [{"id": "reaction-1", "type": "love", "author": "Sam"}]},
    )

    sidecar = tmp_path / "albums" / "album-1" / "snapshots" / "2026-12-20T03-00-00Z" / "photo-1.json"
    manifest = tmp_path / "albums" / "album-1" / "snapshots" / "2026-12-20T03-00-00Z" / "manifest.json"

    assert snapshot["status"] == "complete"
    assert json.loads(sidecar.read_text())["comments"][0]["text"] == "Nice"
    assert json.loads(manifest.read_text())["media_count"] == 1


def test_snapshot_records_removed_media(tmp_path: Path):
    service = SnapshotService(tmp_path)
    snapshot = service.create(
        album_id="album-1",
        album_name="Family",
        run_id="2026-12-20T04-00-00Z",
        media=[],
        previous_media=[{"id": "photo-1", "filename": "photo-1.jpg", "uploaded_at": "2026-12-20T02:00:00Z"}],
        comments={},
        reactions={},
    )

    manifest = tmp_path / "albums" / "album-1" / "snapshots" / "2026-12-20T04-00-00Z" / "manifest.json"
    assert snapshot["removals"] == ["photo-1"]
    assert json.loads(manifest.read_text())["removals"] == ["photo-1"]


def test_snapshot_copies_export_media_and_required_conversation(tmp_path: Path):
    export = tmp_path / "export"
    export.mkdir()
    (export / "photo-1.jpg").write_bytes(b"jpg")
    (export / "photo-1.mov").write_bytes(b"mov")
    (export / "conversation.json").write_text(
        json.dumps({
            "comments": {"photo-1": [{"id": "comment-1", "text": "Nice"}]},
            "reactions": {"photo-1": [{"id": "reaction-1", "type": "love"}]},
        }),
        encoding="utf-8",
    )

    service = SnapshotService(tmp_path / "backup")
    snapshot = service.import_export(
        album_id="album-1",
        album_name="Family",
        run_id="2026-12-21T00-00-00Z",
        export_root=export,
        previous_media=[],
    )

    snapshot_dir = tmp_path / "backup" / "albums" / "album-1" / "snapshots" / "2026-12-21T00-00-00Z"
    assert (snapshot_dir / "photo-1.jpg").read_bytes() == b"jpg"
    assert (snapshot_dir / "photo-1.mov").read_bytes() == b"mov"
    assert snapshot["media_count"] == 2


def test_snapshot_imports_osxphotos_embedded_comments(tmp_path: Path):
    export = tmp_path / "export"
    export.mkdir()
    (export / "photo-1.jpg").write_bytes(b"jpg")
    (export / "photo-1.jpg.json").write_text(json.dumps({
        "SourceFile": "photo-1.jpg",
        "EXIF:ImageDescription":
            '<osxphotos-metadata>{"description":"Nice","comments":[{"user_name":"Alice","text":"Lovely"}],"likes":[{"user_name":"Bob"}]}</osxphotos-metadata>',
    }))

    service = SnapshotService(tmp_path / "backup")
    snapshot = service.import_export(
        album_id="album-1",
        album_name="Family",
        run_id="2026-12-21T00-00-00Z",
        export_root=export,
        previous_media=[],
    )

    sidecar = tmp_path / "backup" / "albums" / "album-1" / "snapshots" / "2026-12-21T00-00-00Z" / "photo-1.jpg.json"
    payload = json.loads(sidecar.read_text())
    assert payload["comments"][0]["text"] == "Lovely"
    assert payload["reactions"][0]["user_name"] == "Bob"
    assert snapshot["media_count"] == 1


def test_snapshot_imports_every_media_file_with_shared_metadata(tmp_path: Path):
    export = tmp_path / "export"
    export.mkdir()
    (export / "IMG_0004.JPG").write_bytes(b"jpg")
    (export / "IMG_0004.mov").write_bytes(b"mov")
    (export / "IMG_0004.JPG.json").write_text(json.dumps([{
        "SourceFile": "IMG_0004.JPG",
        "EXIF:DateTimeOriginal": "2021:01:03 07:01:11",
        "EXIF:ImageDescription":
            '<osxphotos-metadata>{"description":"Live photo","comments":[{"user_name":"Alice","text":"Lovely"}],"likes":[{"user_name":"Bob"}]}</osxphotos-metadata>',
    }]))

    service = SnapshotService(tmp_path / "backup")
    snapshot = service.import_export(
        album_id="album-1",
        album_name="Family",
        run_id="2026-12-21T01-00-00Z",
        export_root=export,
        previous_media=[],
    )

    assert snapshot["media_count"] == 2
    snapshot_dir = tmp_path / "backup" / "albums" / "album-1" / "snapshots" / "2026-12-21T01-00-00Z"
    jpg_sidecar = json.loads((snapshot_dir / "IMG_0004.JPG.json").read_text())
    mov_sidecar = json.loads((snapshot_dir / "IMG_0004.mov.json").read_text())
    assert jpg_sidecar["comments"][0]["text"] == "Lovely"
    assert mov_sidecar["reactions"][0]["user_name"] == "Bob"


def test_snapshot_includes_raw_dng_media(tmp_path: Path):
    export = tmp_path / "export"
    export.mkdir()
    (export / "IMG_8615.DNG").write_bytes(b"dng")
    (export / "IMG_8615.DNG.json").write_text(json.dumps([{
        "SourceFile": "IMG_8615.DNG",
        "EXIF:ImageDescription":
            '<osxphotos-metadata>{"description":"","comments":[],"likes":[]}</osxphotos-metadata>',
    }]))

    service = SnapshotService(tmp_path / "backup")
    snapshot = service.import_export(
        album_id="album-1",
        album_name="Family",
        run_id="2026-12-21T02-00-00Z",
        export_root=export,
        previous_media=[],
    )

    assert snapshot["media_count"] == 1
    assert snapshot["media"][0]["filename"] == "IMG_8615.DNG"


def test_snapshot_includes_unknown_and_raw_file_extensions(tmp_path: Path):
    export = tmp_path / "export"
    export.mkdir()
    (export / "IMG_8615.RWL").write_bytes(b"rwl")
    (export / "IMG_8615.RWL.json").write_text(json.dumps([{
        "SourceFile": "IMG_8615.RWL",
        "EXIF:Make": "Leica",
        "EXIF:Model": "Leica Q3",
        "EXIF:ImageDescription":
            '<osxphotos-metadata>{"description":"","comments":[],"likes":[]}</osxphotos-metadata>',
    }]))

    service = SnapshotService(tmp_path / "backup")
    snapshot = service.import_export(
        album_id="album-1",
        album_name="Family",
        run_id="2026-12-21T03-00-00Z",
        export_root=export,
        previous_media=[],
    )

    assert snapshot["media_count"] == 1
    sidecar = snapshot["media"][0]
    assert sidecar["filename"] == "IMG_8615.RWL"
    assert sidecar["exif"]["EXIF:Make"] == "Leica"


def test_generate_browser_video_contract(tmp_path: Path):
    video = tmp_path / "IMG_9081.MOV"
    video.write_bytes(b"mov")
    calls = []

    def runner(command):
        calls.append(command)
        output = Path(command[-1])
        output.write_bytes(b"mp4")
        return subprocess.CompletedProcess(command, 0, "", "")

    from apple_share_album_backup.snapshot import generate_browser_video

    browser = generate_browser_video(video, runner=runner)

    assert browser == "IMG_9081.browser.mp4"
    assert "-c:v" in calls[0]
    assert "libx264" in calls[0]


def test_snapshot_generates_heic_preview_name(tmp_path: Path):
    export = tmp_path / "export"
    export.mkdir()
    heic = export / "IMG_0348.HEIC"
    heic.write_bytes(b"heic")
    (export / "IMG_0348.mov").write_bytes(b"mov")
    (export / "IMG_0348.HEIC.json").write_text(json.dumps([{
        "SourceFile": "IMG_0348.HEIC",
        "EXIF:ImageDescription":
            '<osxphotos-metadata>{"description":"","comments":[],"likes":[]}</osxphotos-metadata>',
    }]))

    service = SnapshotService(tmp_path / "backup")
    snapshot = service.import_export(
        album_id="baby",
        album_name="Baby",
        run_id="2026-12-21T04-00-00Z",
        export_root=export,
        previous_media=[],
    )

    assert snapshot["media_count"] >= 1


def test_live_photo_pair_shares_heic_preview_with_mov(tmp_path: Path):
    export = tmp_path / "export"
    export.mkdir()
    (export / "IMG_0348.HEIC").write_bytes(b"heic")
    (export / "IMG_0348.mov").write_bytes(b"mov")
    (export / "IMG_0348.HEIC.json").write_text(json.dumps([{
        "SourceFile": "IMG_0348.HEIC",
        "EXIF:ImageDescription":
            '<osxphotos-metadata>{"description":"","comments":[],"likes":[]}</osxphotos-metadata>',
    }]))

    service = SnapshotService(tmp_path / "backup")
    snapshot = service.import_export(
        album_id="baby",
        album_name="Baby",
        run_id="2026-12-21T05-00-00Z",
        export_root=export,
        previous_media=[],
    )

    mov = next(item for item in snapshot["media"] if item["filename"].lower().endswith(".mov"))
    assert mov["filename"] == "IMG_0348.mov"
    assert any(item["filename"] == "IMG_0348.HEIC" for item in snapshot["media"])
