from pathlib import Path
import json
import subprocess

from apple_share_album_backup.icloud import MacPhotosExportAdapter
from apple_share_album_backup.macos import export_shared_album


def test_mac_export_adapter_accepts_only_exported_files(tmp_path: Path):
    adapter = MacPhotosExportAdapter(export_root=tmp_path)
    (tmp_path / "photo-1.jpg").write_bytes(b"photo")
    (tmp_path / "conversation.json").write_text(
        json.dumps({"comments": [], "reactions": []}),
        encoding="utf-8",
    )

    result = adapter.validate_export()

    assert result["media"] == ["photo-1.jpg"]
    assert result["conversation_complete"] is True


def test_mac_export_adapter_rejects_missing_conversation(tmp_path: Path):
    adapter = MacPhotosExportAdapter(export_root=tmp_path)
    (tmp_path / "photo-1.jpg").write_bytes(b"photo")

    try:
        adapter.validate_export()
    except ValueError as error:
        assert "conversation" in str(error)
    else:
        raise AssertionError("missing conversation sidecar must fail")


def test_export_shared_album_uses_read_only_osxphotos_flags(tmp_path: Path):
    calls = []

    def executor(command):
        calls.append(command)
        return subprocess.CompletedProcess(command, 0, "", "")

    export_shared_album(
        "Family",
        tmp_path / "Family",
        runner=executor,
    )

    command = calls[0]
    assert Path(command[0]).name == "osxphotos"
    assert command[1] == "export"
    assert "--album" in command
    assert "Family" in command
    assert "--shared" in command
    assert "--download-missing" in command
    assert "--sidecar" in command


def test_export_shared_album_raises_for_failed_export(tmp_path: Path):
    def executor(command):
        return subprocess.CompletedProcess(command, 1, "", "failed")

    try:
        export_shared_album(
            "Missing",
            tmp_path / "Missing",
            runner=executor,
        )
    except subprocess.CalledProcessError as error:
        assert error.returncode == 1
    else:
        raise AssertionError("failed osxphotos export must stop the backup")


def test_export_shared_album_passes_report_flag_when_requested(tmp_path: Path):
    calls = []

    def executor(command):
        calls.append(command)
        return subprocess.CompletedProcess(command, 0, "", "")

    report = tmp_path / "Family" / ".osxphotos_report.json"
    export_shared_album(
        "Family",
        tmp_path / "Family",
        report_path=report,
        runner=executor,
    )

    command = calls[0]
    assert "--report" in command
    assert str(report) in command


def test_parse_export_report_keeps_exported_and_skipped_media_only(tmp_path: Path):
    from apple_share_album_backup.macos import parse_export_report

    export_dir = tmp_path / "media"
    export_dir.mkdir()
    report = export_dir / ".osxphotos_report.json"
    report.write_text(
        json.dumps([
            {"filename": str(export_dir / "IMG_0001.JPG"), "exported": True, "new": True, "skipped": False},
            {"filename": str(export_dir / "IMG_0002.HEIC"), "exported": False, "skipped": True},
            {"filename": str(export_dir / "IMG_0001.JPG.json"), "exported": True, "sidecar_json": True},
            {"filename": str(export_dir / "MISSING.JPG"), "exported": False, "missing": True},
            {"filename": str(export_dir / "DELETED.JPG"), "cleanup_deleted_file": True},
        ]),
        encoding="utf-8",
    )

    active = parse_export_report(report, export_dir)

    assert active == {"IMG_0001.JPG", "IMG_0002.HEIC"}


def test_export_shared_album_uses_packaged_metadata_template(tmp_path: Path):
    calls = []

    def executor(command):
        calls.append(command)
        return subprocess.CompletedProcess(command, 0, "", "")

    export_shared_album("Family", tmp_path / "Family", runner=executor)
    template_arg = calls[0][calls[0].index("--description-template") + 1]
    template_path = Path(template_arg.removeprefix("{function:").split("::", 1)[0])
    assert template_path.is_file()
    assert template_path.parent.name == "apple_share_album_backup"
