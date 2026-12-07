"""Write the static tour site: the built viewer with the bundle embedded in ``index.html``."""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

from codetour.export.bundle import TourBundle

ENV_VIEWER_DIST = "CODETOUR_VIEWER_DIST"

_DATA_ELEMENT = re.compile(
    r'(<script\s+id="codetour-data"\s+type="application/json"\s*>)(.*?)(</script>)',
    re.DOTALL,
)


class ViewerNotBuiltError(RuntimeError):
    """The compiled viewer is not available next to the engine."""


def find_viewer_assets(explicit: Path | None = None) -> Path:
    """Locate the built viewer: explicit path, env var, bundled copy or a dev build."""
    candidates: list[Path] = []
    if explicit is not None:
        candidates.append(explicit)
    elif env := os.environ.get(ENV_VIEWER_DIST):
        candidates.append(Path(env))
    else:
        package = Path(__file__).resolve().parent.parent
        candidates += [package / "site_assets", package.parent / "viewer" / "dist"]
    for candidate in candidates:
        if (candidate / "index.html").is_file():
            return candidate
    searched = ", ".join(str(c) for c in candidates)
    raise ViewerNotBuiltError(
        f"No built viewer found (looked in {searched}). "
        "Run `pnpm install && pnpm build` in viewer/."
    )


def _json_for_script(text: str) -> str:
    """Make JSON safe inside ``<script>``: no early ``</script>``, comments or line separators."""
    return (
        text.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace(chr(0x2028), "\\u2028")
        .replace(chr(0x2029), "\\u2029")
    )


def inject_bundle(template_html: str, bundle: TourBundle) -> str:
    """Replace the placeholder data element in the viewer's ``index.html`` with the bundle JSON."""
    payload = _json_for_script(bundle.model_dump_json())
    count = len(_DATA_ELEMENT.findall(template_html))
    if count != 1:
        raise ViewerNotBuiltError(
            'The viewer index.html must contain exactly one <script id="codetour-data"> '
            f"element, found {count}."
        )
    # A function replacement, so backslashes in the payload are not read as group references.
    return _DATA_ELEMENT.sub(lambda m: f"{m.group(1)}{payload}{m.group(3)}", template_html, count=1)


def write_site(bundle: TourBundle, out_dir: Path, assets: Path | None = None) -> Path:
    """Write ``index.html`` (with data), the viewer's assets and ``tour.json``; return the index."""
    source = find_viewer_assets(assets)
    template = (source / "index.html").read_text(encoding="utf-8")
    html = inject_bundle(template, bundle)  # fail before touching the output directory
    out_dir.mkdir(parents=True, exist_ok=True)
    for item in source.iterdir():
        if item.name == "index.html":
            continue
        target = out_dir / item.name
        if item.is_dir():
            shutil.copytree(item, target, dirs_exist_ok=True)
        else:
            shutil.copy2(item, target)
    (out_dir / "tour.json").write_text(
        bundle.tour.model_dump_json(indent=2) + "\n", encoding="utf-8"
    )
    index = out_dir / "index.html"
    index.write_text(html, encoding="utf-8")
    return index
