# Copyright (c) 2026 John Ng (nghyjohn)
# SPDX-License-Identifier: MIT

import json
from pathlib import Path
from typing import Protocol


class ReadOnlyExportSource(Protocol):
    def validate_export(self) -> dict:
        """Validate an existing Mac Photos export without accessing iCloud."""
        ...


class MacPhotosExportAdapter:
    """Reads only files already exported from macOS Photos."""

    def __init__(self, export_root: Path | str):
        self.export_root = Path(export_root)

    def validate_export(self) -> dict:
        conversation_path = self.export_root / "conversation.json"
        if conversation_path.is_file():
            conversation = json.loads(conversation_path.read_text(encoding="utf-8"))
            if not isinstance(conversation.get("comments"), (list, dict)):
                raise ValueError("conversation sidecar comments must be a list or media-ID mapping")
            if not isinstance(conversation.get("reactions"), (list, dict)):
                raise ValueError("conversation sidecar reactions must be a list or media-ID mapping")
        else:
            osxphotos_sidecars = [
                path for path in self.export_root.glob("*.json")
                if not path.name.startswith(".")
            ]
            if not osxphotos_sidecars:
                raise ValueError("missing conversation sidecar")

        media = sorted(
            path.name
            for path in self.export_root.iterdir()
            if path.is_file()
            and path.name != "conversation.json"
            and not path.name.startswith(".")
        )
        if not media:
            raise ValueError("export contains no media")

        return {
            "media": media,
            "conversation_complete": True,
        }
