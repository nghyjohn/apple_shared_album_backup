import argparse
import shutil
from datetime import datetime, timezone
from pathlib import Path

from .config import create_album_setup, load_albums
from .macos import export_shared_album
from .renderer import render_timeline
from .snapshot import SnapshotService
from .preflight import run_preflight


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="apple-share-album-backup",
        description="Read-only Mac Photos Shared Album backup",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    setup = subparsers.add_parser("setup", help="Create albums.json and export folders")
    setup.add_argument("--album-name")
    setup.add_argument("--album-id")
    setup.add_argument("--export-path")
    setup.add_argument("--config", default="albums.json")

    backup = subparsers.add_parser("backup", help="Export and snapshot one configured album")
    backup.add_argument("--config", default="albums.json")
    backup.add_argument(
        "--album-id",
        help="Album ID; defaults to the only album in albums.json",
    )
    backup.add_argument("--backup-root", default=".")
    backup.add_argument("--render-root", default="site")

    render = subparsers.add_parser("render", help="Render the static timeline")
    render.add_argument("--backup-root", default=".")
    render.add_argument("--render-root", default="site")

    clean = subparsers.add_parser("clean", help="Remove the generated static site")
    clean.add_argument("--render-root", default="site")

    preflight = subparsers.add_parser("preflight", help="Diagnose macOS Photos backup readiness")
    preflight.add_argument("--config", default="albums.json")
    preflight.add_argument("--album-id")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "clean":
        render_root = Path(args.render_root).expanduser()
        if render_root.exists():
            shutil.rmtree(render_root)
            print(f"Removed {render_root}")
        else:
            print(f"{render_root} does not exist")
        return 0

    if args.command == "preflight":
        config_path = Path(args.config).expanduser()
        album_name = None
        export_path = None
        if config_path.is_file():
            albums = load_albums(config_path)
            if args.album_id:
                album = next((item for item in albums if item["id"] == args.album_id), None)
            elif len(albums) == 1:
                album = albums[0]
            else:
                album = None
            if album:
                album_name = album["name"]
                export_path = album["export_path"]
            elif args.album_id:
                print(f"[FAIL] Album ID: {args.album_id} was not found in {config_path}")
                return 1

        checks = run_preflight(
            config_path=config_path,
            album_name=album_name,
            export_path=export_path,
        )
        failed = False
        for check in checks:
            print(f"[{'OK' if check.ok else 'FAIL'}] {check.name}: {check.detail}")
            if not check.ok:
                failed = True
        return 1 if failed else 0

    if args.command == "setup":
        album_name = args.album_name or input("Shared Album name: ").strip()
        if not album_name:
            raise SystemExit("Shared Album name is required")
        album = create_album_setup(
            args.config,
            album_name,
            album_id=args.album_id,
            export_path=args.export_path,
        )
        print(f"Created {args.config}")
        print(f"Created {album['export_path']}")
        return 0

    if args.command == "render":
        render_timeline(args.backup_root, args.render_root)
        return 0

    config_path = Path(args.config).expanduser()
    if not config_path.is_file():
        album_name = input("Shared Album name: ").strip()
        if not album_name:
            raise SystemExit("Shared Album name is required")
        album = create_album_setup(config_path, album_name)
        print(f"Created {config_path}")
        print(f"Created {album['export_path']}")
        albums = [album]
    else:
        albums = load_albums(args.config)
    if args.album_id:
        album = next((item for item in albums if item["id"] == args.album_id), None)
    elif len(albums) == 1:
        album = albums[0]
    else:
        raise SystemExit(
            "multiple albums configured; pass --album-id <id>"
        )
    if album is None:
        raise SystemExit(f"album id not found in config: {args.album_id}")

    checks = run_preflight(
        config_path=config_path,
        album_name=album["name"],
        export_path=album["export_path"],
    )
    failures = [check for check in checks if not check.ok and check.name not in {"ffmpeg"}]
    if failures:
        details = "\n".join(f"- {check.name}: {check.detail}" for check in failures)
        raise SystemExit(f"Preflight failed:\n{details}")

    destination = Path(album["export_path"]).expanduser()
    export_shared_album(album["name"], destination)

    run_id = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%SZ")
    backup_root = Path(args.backup_root)
    service = SnapshotService(backup_root)
    manifest_path = backup_root / "albums" / album["id"] / "manifest.json"
    previous_media = []
    if manifest_path.is_file():
        import json
        previous_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        previous_media = previous_manifest.get("media", [])

    service.import_export(
        album_id=album["id"],
        album_name=album["name"],
        run_id=run_id,
        export_root=destination,
        previous_media=previous_media,
    )
    render_timeline(backup_root, args.render_root)
    return 0
