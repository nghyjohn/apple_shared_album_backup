# Copyright (c) 2026 John Ng (nghyjohn)
# SPDX-License-Identifier: MIT

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .macos import Runner, find_osxphotos, list_albums


@dataclass(frozen=True)
class PreflightCheck:
    name: str
    ok: bool
    detail: str
    optional: bool = False


def _match_album_name(album_name: str, candidates: list[str]) -> str | None:
    for candidate in candidates:
        if candidate == album_name:
            return candidate
    target = album_name.lower()
    for candidate in candidates:
        if candidate.lower() == target:
            return candidate
    return None


def _check(
    config_path: Path,
    album_name: str | None,
    export_path: str | None,
    *,
    runner: Runner = subprocess.run,
) -> list[PreflightCheck]:
    checks = []

    checks.append(PreflightCheck(
        "Operating system",
        sys.platform == "darwin",
        "macOS" if sys.platform == "darwin" else f"{sys.platform} is unsupported",
    ))

    osxphotos = find_osxphotos()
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
        optional=True,
    ))

    checks.append(PreflightCheck(
        "Configuration",
        config_path.is_file(),
        str(config_path) if config_path.is_file() else f"{config_path} does not exist",
    ))

    shared_album_ok = False
    if album_name:
        shared_albums, regular_albums, error = list_albums(
            executable=osxphotos,
            runner=runner,
        )
        if shared_albums is None:
            checks.append(PreflightCheck(
                "Shared Album",
                False,
                f"unable to list Shared Albums from Photos ({error})",
            ))
        else:
            matched_shared = _match_album_name(album_name, shared_albums)
            if matched_shared is not None:
                shared_album_ok = True
                checks.append(PreflightCheck(
                    "Shared Album",
                    True,
                    f"{matched_shared} was found in osxphotos Shared Albums",
                ))
            else:
                matched_regular = _match_album_name(album_name, regular_albums or [])
                if matched_regular is not None:
                    detail = (
                        f"'{album_name}' is a regular album, not a Shared Album"
                    )
                elif shared_albums:
                    available = ", ".join(sorted(shared_albums))
                    detail = f"'{album_name}' was not found in Shared Albums (available: {available})"
                else:
                    detail = f"'{album_name}' was not found; no Shared Albums were returned by osxphotos"
                checks.append(PreflightCheck("Shared Album", False, detail))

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
        if library.is_dir():
            checks.append(PreflightCheck("Photos library", True, str(library)))
        elif shared_album_ok:
            checks.append(PreflightCheck(
                "Photos library",
                True,
                "using active non-default Photos library detected by osxphotos",
            ))
        else:
            checks.append(PreflightCheck(
                "Photos library",
                False,
                "No system Photos library found at the default path (custom library paths are still supported by osxphotos)",
                optional=True,
            ))

    return checks


def run_preflight(
    *,
    config_path: Path | str,
    album_name: str | None = None,
    export_path: str | None = None,
    runner: Runner = subprocess.run,
) -> list[PreflightCheck]:
    return _check(Path(config_path), album_name, export_path, runner=runner)
