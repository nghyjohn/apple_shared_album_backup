import json
import subprocess
import shutil
import sys
from pathlib import Path
from collections.abc import Callable


Runner = Callable[[list[str]], subprocess.CompletedProcess]


def parse_export_report(report_path: Path | str, export_root: Path | str) -> set[str] | None:
    report = Path(report_path).expanduser()
    if not report.is_file():
        return None
    try:
        entries = json.loads(report.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(entries, list):
        return None

    root_resolved = Path(export_root).expanduser().resolve()
    active: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        if (
            entry.get("cleanup_deleted_file")
            or entry.get("cleanup_deleted_directory")
            or entry.get("missing")
            or entry.get("sidecar_json")
            or entry.get("sidecar_xmp")
            or entry.get("sidecar_exiftool")
            or entry.get("sidecar_user")
        ):
            continue
        if not (
            entry.get("exported")
            or entry.get("skipped")
            or entry.get("updated")
            or entry.get("new")
        ):
            continue
        raw_filename = entry.get("filename")
        if not raw_filename:
            continue
        file_path = Path(str(raw_filename))
        try:
            rel = file_path.resolve().relative_to(root_resolved)
            name = rel.as_posix()
        except ValueError:
            name = file_path.name
        if not name or name.startswith(".") or name.lower().endswith(".json"):
            continue
        active.add(name)
    return active


def export_shared_album(
    album_name: str,
    destination: Path | str,
    *,
    executable: str | None = None,
    report_path: Path | str | None = None,
    runner: Runner = subprocess.run,
) -> subprocess.CompletedProcess:
    destination = Path(destination).expanduser()
    destination.mkdir(parents=True, exist_ok=True)
    sibling = Path(sys.executable).with_name("osxphotos")
    osxphotos = executable or (str(sibling) if sibling.is_file() else shutil.which("osxphotos"))
    if not osxphotos:
        raise RuntimeError(
            "osxphotos is not installed or not on PATH; "
            "install it in the macOS environment and retry"
        )

    template = Path(__file__).resolve().parents[2] / "scripts" / "osxphotos_metadata_template.py"
    command = [
        osxphotos,
        "export",
        str(destination),
        "--album",
        album_name,
        "--shared",
        "--sidecar",
        "json",
        "--download-missing",
        "--update",
        "--touch-file",
        "--exportdb",
        str(destination / ".osxphotos_export.db"),
        "--description-template",
        f"{{function:{template}::render}}",
    ]
    if report_path is not None:
        command.extend(["--report", str(Path(report_path).expanduser())])
    result = runner(command)
    if result.returncode != 0:
        raise subprocess.CalledProcessError(
            result.returncode,
            command,
            output=result.stdout,
            stderr=result.stderr,
        )
    return result
