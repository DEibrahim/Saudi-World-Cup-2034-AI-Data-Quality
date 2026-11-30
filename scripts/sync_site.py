"""Mirror the portfolio source (site/) into the repository root for GitHub Pages.

Usage (from repository root):
    python -m scripts.sync_site

GitHub Pages serves files from the repository root, so index.html, styles.css,
script.js, favicon.svg and assets/ must be duplicated there. This script keeps
both copies identical. `site/` remains the single source of truth for edits.
"""

from __future__ import annotations

import filecmp
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "site"

# README.md is intentionally excluded: the root README documents the whole
# repository, while site/README.md documents the portfolio subfolder.
FILES = ("index.html", "styles.css", "script.js", "favicon.svg")
DIRS = ("assets",)


def main() -> None:
    changed: list[str] = []

    for name in FILES:
        src = SOURCE / name
        dst = ROOT / name
        if not src.exists():
            print(f"SKIP (missing in site/): {name}")
            continue
        if not dst.exists() or not filecmp.cmp(src, dst, shallow=False):
            shutil.copy2(src, dst)
            changed.append(name)

    for name in DIRS:
        src_dir = SOURCE / name
        dst_dir = ROOT / name
        if not src_dir.exists():
            continue
        dst_dir.mkdir(parents=True, exist_ok=True)
        for src in src_dir.rglob("*"):
            if not src.is_file():
                continue
            rel = src.relative_to(src_dir)
            dst = dst_dir / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            if not dst.exists() or not filecmp.cmp(src, dst, shallow=False):
                shutil.copy2(src, dst)
                changed.append(f"{name}/{rel.as_posix()}")

    if changed:
        print("Synced -> root: " + ", ".join(changed))
    else:
        print("Already in sync — nothing to copy.")


if __name__ == "__main__":
    main()
