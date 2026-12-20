import json
from pathlib import Path

from apple_share_album_backup.config import create_album_setup, load_albums
from apple_share_album_backup.cli import build_parser, main
from apple_share_album_backup.preflight import PreflightCheck, run_preflight


def test_load_albums_accepts_named_album_configuration(tmp_path: Path):
    config = tmp_path / "albums.json"
    config.write_text(json.dumps({
        "albums": [
            {"id": "family", "name": "Family", "export_path": "~/Downloads/Family"}
        ]
    }))

    albums = load_albums(config)

    assert albums[0]["id"] == "family"
    assert albums[0]["name"] == "Family"
    assert albums[0]["export_path"].endswith("Downloads/Family")


def test_backup_album_id_is_optional(tmp_path: Path):
    args = build_parser().parse_args(["backup"])

    assert args.config == "albums.json"
    assert args.album_id is None


def test_setup_creates_config_and_export_directory(tmp_path: Path):
    config = tmp_path / "albums.json"
    export = tmp_path / "Family"

    album = create_album_setup(
        config,
        "Family",
        album_id="family",
        export_path=export,
    )

    assert album["id"] == "family"
    assert config.is_file()
    assert (export / "conversation.json").is_file()


def test_clean_removes_generated_site(tmp_path: Path, monkeypatch):
    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text("<!doctype html>")
    monkeypatch.chdir(tmp_path)

    assert main(["clean"]) == 0
    assert not site.exists()


def test_preflight_reports_missing_configuration(tmp_path: Path):
    checks = run_preflight(config_path=tmp_path / "missing.json")

    configuration = next(check for check in checks if check.name == "Configuration")
    assert configuration.ok is False
    assert "does not exist" in configuration.detail
