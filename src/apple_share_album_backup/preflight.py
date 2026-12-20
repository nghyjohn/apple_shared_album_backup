import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PreflightCheck:
    name: str
    ok: bool
    detail: str


def _check(config_path: Path, album_name: str | None, export_path: str | None) -> list[PreflightCheck]:
    checks = []

    checks.append(PreflightCheck(
        "Operating system",
        sys.platform == "darwin",
        "macOS" if sys.platform == "darwin" else f"{sys.platform} is unsupported",
    ))

    sibling_osxphotos = Path(sys.executable).with_name("osxphotos")
    osxphotos = sibling_osxphotos if sibling_osxphotos.is_file() else shutil.which("osxphotos")
    checks.append(PreflightCheck(
        "osxphotos",
        osxphotos is not None,
        str(osxphotos) if osxphotos else "osxphotos is missing from the project environment or PATH",
    ))

    checks.append(PreflightCheck(
        "sips",
        Path("/usr/bin/sips").is_file(),
        "/usr/bin/sips" if Path("/usr/bin/sips").is_file() else "macOS sips tool is missing",
    ))

    ffmpeg = shutil.which("ffmpeg")
    checks.append(PreflightCheck(
        "ffmpeg",
        ffmpeg is not None,
        str(ffmpeg) if ffmpeg else "optional; MOV browser renditions will be unavailable",
    ))

    checks.append(PreflightCheck(
        "Configuration",
        config_path.is_file(),
        str(config_path) if config_path.is_file() else f"{config_path} does not exist",
    ))

    if album_name:
        try:
            album_check = subprocess.run(
                [osxphotos, "albums", "--json"],
                capture_output=True,
                text=True,
            ) if osxphotos else None
            album_visible = bool(
                album_check
                and album_check.returncode == 0
                and album_name.lower() in album_check.stdout.lower()
            )
            checks.append(PreflightCheck(
                "Shared Album",
                album_visible,
                f"{album_name} was found in osxphotos album listing"
                if album_visible
                else f"{album_name} was not found or Photos database access failed",
            ))
        except OSError as error:
            checks.append(PreflightCheck("Shared Album", False, str(error)))

    if export_path:
        destination = Path(export_path).expanduser()
        try:
            destination.mkdir(parents=True, exist_ok=True)
            stat = os.statvfs(destination)
            free_gb = (stat.f_bavail * stat.f_frsize) / (1024 ** 3)
            checks.append(PreflightCheck(
                "Export directory",
                os.access(destination, os.W_OK),
                f"{destination} ({free_gb:.1f} GB free)",
            ))
        except OSError as error:
            checks.append(PreflightCheck("Export directory", False, str(error)))

    if sys.platform == "darwin":
        library = Path.home() / "Pictures" / "Photos Library.photoslibrary"
        checks.append(PreflightCheck(
            "Photos library",
            library.is_dir(),
            str(library) if library.is_dir() else "No system Photos library found at the default path",
        ))

    return checks


def run_preflight(
    *,
    config_path: Path | str,
    album_name: str | None = None,
    export_path: str | None = None,
) -> list[PreflightCheck]:
    return _check(Path(config_path), album_name, export_path)
