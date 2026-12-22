# Copyright (c) 2026 John Ng (nghyjohn)
# SPDX-License-Identifier: MIT

import argparse
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .config import create_album_setup, load_albums
from .macos import export_shared_album, list_shared_albums, parse_export_report
from .renderer import render_timeline
from .snapshot import SnapshotService
from .preflight import run_preflight


_PER_ALBUM_CHECKS = {"Shared Album", "Export directory"}


def _resolve_export_destination(album: dict, backup_root: Path) -> Path:
    export_path = album.get("export_path")
    if export_path:
        return Path(export_path).expanduser()
    return backup_root / "albums" / album["id"] / "media"


def _prompt_album_name() -> str:
    available, _ = list_shared_albums()
    if available:
        choices = sorted(available, key=str.lower)
        print("Available Shared Albums:")
        for index, name in enumerate(choices, start=1):
            print(f"  {index}. {name}")
        raw = input("Shared Album name (or number): ").strip()
        if raw.isdigit():
            selected = int(raw)
            if 1 <= selected <= len(choices):
                return choices[selected - 1]
        return raw
    return input("Shared Album name: ").strip()


def _format_check_status(ok: bool, optional: bool) -> str:
    if ok:
        return "OK"
    return "WARN" if optional else "FAIL"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="apple-share-album-backup",
        description="Read-only Mac Photos Shared Album backup",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    setup = subparsers.add_parser("setup", help="Add or update an album in albums.json")
    setup.add_argument("--album-name")
    setup.add_argument("--album-id")
    setup.add_argument("--export-path")
    setup.add_argument("--config", default="albums.json")
    setup.add_argument("--backup-root", default=".")

    backup = subparsers.add_parser("backup", help="Export and snapshot configured album(s)")
    backup.add_argument("--config", default="albums.json")
    backup.add_argument(
        "--album-id",
        help="Album ID; defaults to the only album in albums.json",
    )
    backup.add_argument(
        "--all",
        action="store_true",
        dest="all_albums",
        help="Back up all configured albums in albums.json",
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
    preflight.add_argument("--backup-root", default=".")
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
        backup_root = Path(args.backup_root).expanduser()
        target_albums: list[dict | None] = [None]
        empty_config = False
        if config_path.is_file():
            albums = load_albums(config_path)
            if args.album_id:
                album = next((item for item in albums if item["id"] == args.album_id), None)
                if album is None:
                    configured = ", ".join(item["id"] for item in albums)
                    suffix = f" (configured: {configured})" if configured else ""
                    print(f"[FAIL] Album ID: {args.album_id} was not found in {config_path}{suffix}")
                    return 1
                target_albums = [album]
            elif albums:
                target_albums = list(albums)
            else:
                empty_config = True

        failed = False
        seen_global: set[str] = set()
        multi_album = len(target_albums) > 1
        for album in target_albums:
            album_name = album["name"] if album else None
            export_path = str(_resolve_export_destination(album, backup_root)) if album else None
            checks = run_preflight(
                config_path=config_path,
                album_name=album_name,
                export_path=export_path,
            )
            for check in checks:
                if check.name not in _PER_ALBUM_CHECKS:
                    if check.name in seen_global:
                        continue
                    seen_global.add(check.name)
                    label = check.name
                elif multi_album and album is not None:
                    label = f"{check.name} ({album['id']})"
                else:
                    label = check.name
                status = _format_check_status(check.ok, check.optional)
                print(f"[{status}] {label}: {check.detail}")
                if not check.ok and not check.optional:
                    failed = True

        if empty_config:
            print(f"[FAIL] Configuration: {config_path} contains no albums")
            failed = True
        return 1 if failed else 0

    if args.command == "setup":
        album_name = args.album_name or _prompt_album_name()
        if not album_name:
            raise SystemExit("Shared Album name is required")
        album = create_album_setup(
            args.config,
            album_name,
            album_id=args.album_id,
            export_path=args.export_path,
            backup_root=args.backup_root,
        )
        print(f"Saved {args.config} (album id: {album['id']})")
        print(f"Created {album.get('export_path') or album['media_path']}")
        return 0

    if args.command == "render":
        render_timeline(args.backup_root, args.render_root)
        return 0

    config_path = Path(args.config).expanduser()
    backup_root = Path(args.backup_root).expanduser()
    if not config_path.is_file():
        album_name = _prompt_album_name()
        if not album_name:
            raise SystemExit("Shared Album name is required")
        album = create_album_setup(config_path, album_name, backup_root=backup_root)
        print(f"Saved {config_path} (album id: {album['id']})")
        print(f"Created {album.get('export_path') or album['media_path']}")
        albums = [album]
    else:
        albums = load_albums(config_path)

    if not albums:
        raise SystemExit(f"no albums configured in {config_path}; run 'setup' first")
    if args.all_albums and args.album_id:
        raise SystemExit("pass either --album-id or --all, not both")
    if args.all_albums:
        target_albums = albums
    elif args.album_id:
        matched = next((item for item in albums if item["id"] == args.album_id), None)
        if matched is None:
            configured = ", ".join(item["id"] for item in albums)
            raise SystemExit(
                f"album id not found in config: {args.album_id} (configured: {configured})"
            )
        target_albums = [matched]
    elif len(albums) == 1:
        target_albums = [albums[0]]
    else:
        configured = ", ".join(item["id"] for item in albums)
        raise SystemExit(
            f"multiple albums configured ({configured}); pass --album-id <id> or --all"
        )

    service = SnapshotService(backup_root)
    for album in target_albums:
        media_dir = backup_root / "albums" / album["id"] / "media"
        destination = _resolve_export_destination(album, backup_root)

        checks = run_preflight(
            config_path=config_path,
            album_name=album["name"],
            export_path=str(destination),
        )
        failures = [check for check in checks if not check.ok and not check.optional]
        if failures:
            details = "\n".join(f"- {check.name}: {check.detail}" for check in failures)
            raise SystemExit(f"Preflight failed for {album['id']}:\n{details}")

        run_id = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%SZ")
        manifest_path = backup_root / "albums" / album["id"] / "manifest.json"
        previous_media = []
        if manifest_path.is_file():
            previous_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            previous_media = previous_manifest.get("media", [])

        print(f"Backing up \"{album['name']}\" ({album['id']}) -> {destination}")
        report_path = destination / f".osxphotos_report_{run_id}.json"
        try:
            export_shared_album(album["name"], destination, report_path=report_path)
            active_media = parse_export_report(report_path, destination)
            manifest = service.import_export(
                album_id=album["id"],
                album_name=album["name"],
                run_id=run_id,
                export_root=destination,
                previous_media=previous_media,
                active_media=active_media,
            )
        finally:
            if report_path.exists():
                report_path.unlink()

        removals_count = len(manifest.get("removals", []))
        print(
            f"Backed up \"{album['name']}\" ({run_id}): "
            f"{manifest['media_count']} item(s), {removals_count} removal(s)"
        )
        if album.get("export_path") and destination.resolve() != media_dir.resolve():
            print(
                f"Tip: remove 'export_path' from {config_path} to export directly into "
                f"{media_dir} without keeping a separate staging folder."
            )

    render_root = Path(args.render_root).expanduser()
    render_timeline(backup_root, render_root)
    print(f"Rendered timeline: {render_root / 'index.html'}")
    return 0
