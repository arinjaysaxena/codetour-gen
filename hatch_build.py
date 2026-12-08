"""Hatch build hook that bundles the compiled viewer into release wheels."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class ViewerAssetsHook(BuildHookInterface):
    PLUGIN_NAME = "custom"

    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        if self.target_name != "wheel" or version == "editable":
            # Editable installs (uv sync, pip install -e) read viewer/dist directly at runtime,
            # so a fresh checkout can be installed before the viewer has been built.
            return
        dist = Path(self.root) / "viewer" / "dist"
        if not (dist / "index.html").is_file():
            raise FileNotFoundError(
                "viewer/dist is missing; run `pnpm install && pnpm build` in viewer/ "
                "before building a wheel"
            )
        build_data["force_include"][str(dist)] = "codetour/site_assets"
