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


def test_load_albums_allows_omitting_export_path(tmp_path: Path):
    config = tmp_path / "albums.json"
    config.write_text(json.dumps({
        "albums": [
            {"id": "family", "name": "Family"}
        ]
    }))

    albums = load_albums(config)

    assert albums == [{"id": "family", "name": "Family", "export_path": None}]


def test_setup_defaults_to_album_media_directory_without_staging_export_path(tmp_path: Path):
    config = tmp_path / "albums.json"

    album = create_album_setup(
        config,
        "Family",
        album_id="family",
        backup_root=tmp_path,
    )

    saved = json.loads(config.read_text(encoding="utf-8"))
    assert saved == {"albums": [{"id": "family", "name": "Family"}]}
    assert album["export_path"] is None
    assert (tmp_path / "albums" / "family" / "media").is_dir()


def test_backup_exports_directly_to_media_store_and_cleans_up_report(tmp_path: Path, monkeypatch):
    import apple_share_album_backup.cli as cli_module

    config = tmp_path / "albums.json"
    create_album_setup(config, "Family", album_id="family", backup_root=tmp_path)
    export_calls = []

    def fake_preflight(*, config_path, album_name=None, export_path=None):
        return [PreflightCheck("Operating system", True, "macOS")]

    def fake_export(album_name, destination, *, report_path=None, **kwargs):
        dest = Path(destination)
        dest.mkdir(parents=True, exist_ok=True)
        photo = dest / "IMG_0001.JPG"
        photo.write_bytes(b"jpg-bytes")
        (dest / "IMG_0001.JPG.json").write_text(
            json.dumps([{
                "SourceFile": "IMG_0001.JPG",
                "EXIF:ImageDescription": '<osxphotos-metadata>{"description":"Hello","comments":[],"likes":[]}</osxphotos-metadata>',
            }]),
            encoding="utf-8",
        )
        assert report_path is not None
        Path(report_path).write_text(
            json.dumps([
                {"filename": str(photo), "exported": True, "new": True, "skipped": False, "sidecar_json": False},
                {"filename": str(dest / "IMG_0001.JPG.json"), "exported": True, "sidecar_json": True},
            ]),
            encoding="utf-8",
        )
        export_calls.append((album_name, dest, Path(report_path)))

    monkeypatch.setattr(cli_module, "run_preflight", fake_preflight)
    monkeypatch.setattr(cli_module, "export_shared_album", fake_export)

    rc = main([
        "backup",
        "--config",
        str(config),
        "--backup-root",
        str(tmp_path),
        "--render-root",
        str(tmp_path / "site"),
    ])

    assert rc == 0
    expected_media_dir = tmp_path / "albums" / "family" / "media"
    assert len(export_calls) == 1
    assert export_calls[0][1] == expected_media_dir
    assert not export_calls[0][2].exists()
    assert (expected_media_dir / "IMG_0001.JPG").read_bytes() == b"jpg-bytes"
    snapshots = list((tmp_path / "albums" / "family" / "snapshots").iterdir())
    assert len(snapshots) == 1
    assert not (snapshots[0] / "IMG_0001.JPG").exists()
    index = (tmp_path / "site" / "index.html").read_text(encoding="utf-8")
    assert "../albums/family/media/IMG_0001.JPG" in index
