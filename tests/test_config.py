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


def test_setup_preserves_existing_albums_and_creates_parent_dirs(tmp_path: Path):
    config = tmp_path / "nested" / "albums.json"
    create_album_setup(config, "Family", album_id="family", backup_root=tmp_path)
    create_album_setup(config, "Travel", album_id="travel", backup_root=tmp_path)
    create_album_setup(config, "Family Updated", album_id="family", backup_root=tmp_path)

    albums = load_albums(config)
    assert [(a["id"], a["name"]) for a in albums] == [
        ("family", "Family Updated"),
        ("travel", "Travel"),
    ]


def test_setup_generates_deterministic_id_for_non_ascii_album_name(tmp_path: Path):
    config = tmp_path / "albums.json"
    first = create_album_setup(config, "家庭相簿", backup_root=tmp_path)
    second = create_album_setup(config, "家庭相簿", backup_root=tmp_path)

    assert first["id"].startswith("album-")
    assert first["id"] == second["id"]
    assert len(load_albums(config)) == 1


def test_preflight_requires_exact_shared_album_match_and_rejects_regular_album(tmp_path: Path):
    import subprocess

    config = tmp_path / "albums.json"
    config.write_text('{"albums": []}', encoding="utf-8")

    payload = json.dumps({
        "albums": {"RegularOnly": 12},
        "shared albums": {"Family Trip": 5, "Baby": 8},
    })

    def fake_runner(command):
        return subprocess.CompletedProcess(command, 0, payload, "")

    # Substring must NOT match "Family Trip"
    checks_sub = run_preflight(config_path=config, album_name="Fam", runner=fake_runner)
    shared_sub = next(c for c in checks_sub if c.name == "Shared Album")
    assert shared_sub.ok is False
    assert "Family Trip" in shared_sub.detail

    # Regular album must NOT match Shared Album
    checks_reg = run_preflight(config_path=config, album_name="RegularOnly", runner=fake_runner)
    shared_reg = next(c for c in checks_reg if c.name == "Shared Album")
    assert shared_reg.ok is False
    assert "regular album" in shared_reg.detail

    # Exact case-insensitive Shared Album name matches
    checks_ok = run_preflight(config_path=config, album_name="family trip", runner=fake_runner)
    shared_ok = next(c for c in checks_ok if c.name == "Shared Album")
    assert shared_ok.ok is True


def test_preflight_treats_optional_ffmpeg_as_warn_and_exits_zero(tmp_path: Path, monkeypatch, capsys):
    import apple_share_album_backup.cli as cli_module

    config = tmp_path / "albums.json"
    create_album_setup(config, "Family", album_id="family", backup_root=tmp_path)

    def fake_preflight(*, config_path, album_name=None, export_path=None):
        return [
            PreflightCheck("Operating system", True, "macOS"),
            PreflightCheck("ffmpeg", False, "optional; MOV browser renditions will be unavailable", optional=True),
            PreflightCheck("Shared Album", True, f"{album_name} found"),
        ]

    monkeypatch.setattr(cli_module, "run_preflight", fake_preflight)
    rc = main(["preflight", "--config", str(config), "--backup-root", str(tmp_path)])
    out = capsys.readouterr().out

    assert rc == 0
    assert "[WARN] ffmpeg:" in out


def test_preflight_checks_all_configured_albums_when_multiple_exist(tmp_path: Path, monkeypatch, capsys):
    import apple_share_album_backup.cli as cli_module

    config = tmp_path / "albums.json"
    create_album_setup(config, "Family", album_id="family", backup_root=tmp_path)
    create_album_setup(config, "Travel", album_id="travel", backup_root=tmp_path)
    checked_albums = []

    def fake_preflight(*, config_path, album_name=None, export_path=None):
        checked_albums.append(album_name)
        return [
            PreflightCheck("Operating system", True, "macOS"),
            PreflightCheck("Shared Album", album_name == "Family", f"checked {album_name}"),
        ]

    monkeypatch.setattr(cli_module, "run_preflight", fake_preflight)
    rc = main(["preflight", "--config", str(config), "--backup-root", str(tmp_path)])
    out = capsys.readouterr().out

    assert rc == 1
    assert checked_albums == ["Family", "Travel"]
    assert "[OK] Shared Album (family):" in out
    assert "[FAIL] Shared Album (travel):" in out
    assert out.count("[OK] Operating system:") == 1


def test_backup_all_backs_up_every_configured_album_and_prints_summary(tmp_path: Path, monkeypatch, capsys):
    import apple_share_album_backup.cli as cli_module

    config = tmp_path / "albums.json"
    create_album_setup(config, "Family", album_id="family", backup_root=tmp_path)
    create_album_setup(config, "Travel", album_id="travel", backup_root=tmp_path)
    exported = []

    def fake_preflight(*, config_path, album_name=None, export_path=None):
        return [
            PreflightCheck("Operating system", True, "macOS"),
            PreflightCheck("ffmpeg", False, "optional", optional=True),
        ]

    def fake_export(album_name, destination, *, report_path=None, **kwargs):
        dest = Path(destination)
        dest.mkdir(parents=True, exist_ok=True)
        fname = f"{album_name.lower()}.jpg"
        photo = dest / fname
        photo.write_bytes(b"jpg")
        (dest / f"{fname}.json").write_text(
            json.dumps([{
                "SourceFile": fname,
                "EXIF:ImageDescription": '<osxphotos-metadata>{"description":"","comments":[],"likes":[]}</osxphotos-metadata>',
            }]),
            encoding="utf-8",
        )
        Path(report_path).write_text(
            json.dumps([{"filename": str(photo), "exported": True}]),
            encoding="utf-8",
        )
        exported.append(album_name)

    monkeypatch.setattr(cli_module, "run_preflight", fake_preflight)
    monkeypatch.setattr(cli_module, "export_shared_album", fake_export)

    rc = main([
        "backup",
        "--all",
        "--config",
        str(config),
        "--backup-root",
        str(tmp_path),
        "--render-root",
        str(tmp_path / "site"),
    ])
    out = capsys.readouterr().out

    assert rc == 0
    assert exported == ["Family", "Travel"]
    assert 'Backed up "Family"' in out
    assert 'Backed up "Travel"' in out
    assert "Rendered timeline:" in out


def test_backup_empty_albums_reports_clear_error(tmp_path: Path):
    config = tmp_path / "albums.json"
    config.write_text('{"albums": []}', encoding="utf-8")

    try:
        main(["backup", "--config", str(config), "--backup-root", str(tmp_path)])
    except SystemExit as error:
        assert "no albums configured" in str(error)
    else:
        raise AssertionError("empty albums.json should raise SystemExit")


def test_setup_interactive_prompt_selects_from_discovered_shared_albums(tmp_path: Path, monkeypatch, capsys):
    import apple_share_album_backup.cli as cli_module

    config = tmp_path / "albums.json"
    monkeypatch.setattr(cli_module, "list_shared_albums", lambda: (["Travel", "Baby"], ""))
    monkeypatch.setattr("builtins.input", lambda prompt: "2")

    rc = main(["setup", "--config", str(config), "--backup-root", str(tmp_path)])
    out = capsys.readouterr().out

    assert rc == 0
    assert "1. Baby" in out
    assert "2. Travel" in out
    albums = load_albums(config)
    assert albums == [{"id": "travel", "name": "Travel", "export_path": None}]


def test_config_rejects_path_traversal_album_id(tmp_path: Path):
    config = tmp_path / "albums.json"
    config.write_text(json.dumps({"albums": [{"id": "../escape", "name": "Bad"}]}), encoding="utf-8")

    try:
        load_albums(config)
    except ValueError as error:
        assert "album ID" in str(error)
    else:
        raise AssertionError("path traversal album ID must fail load_albums")

    try:
        create_album_setup(tmp_path / "ok.json", "Bad", album_id="../escape", backup_root=tmp_path)
    except ValueError as error:
        assert "album ID" in str(error)
    else:
        raise AssertionError("path traversal album ID must fail create_album_setup")


def test_cli_version_flag_outputs_package_version(capsys):
    from apple_share_album_backup import __version__

    try:
        main(["--version"])
    except SystemExit as exc:
        assert exc.code == 0
    else:
        raise AssertionError("--version must exit cleanly")

    out = capsys.readouterr().out
    assert f"apple-share-album-backup {__version__}" in out

