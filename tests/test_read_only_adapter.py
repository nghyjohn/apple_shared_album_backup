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
