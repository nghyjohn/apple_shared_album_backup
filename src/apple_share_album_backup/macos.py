import subprocess
import shutil
import sys
from pathlib import Path
from collections.abc import Callable


Runner = Callable[[list[str]], subprocess.CompletedProcess]


def export_shared_album(
    album_name: str,
    destination: Path | str,
    *,
    executable: str | None = None,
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
    result = runner(command)
    if result.returncode != 0:
        raise subprocess.CalledProcessError(
            result.returncode,
            command,
            output=result.stdout,
            stderr=result.stderr,
        )
    return result
