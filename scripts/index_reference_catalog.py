"""Build a local visual-reference manifest from labelled image folders.

Run from the project root: python scripts/index_reference_catalog.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.reference_catalog import CATALOG_DIR, CATALOG_PATH, GENERATED_CATALOG_PATH, image_features


ROOT = CATALOG_DIR / "images"
EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


def main() -> None:
    entries = []
    for image_path in sorted(ROOT.glob("*/*")) if ROOT.exists() else []:
        if image_path.suffix.lower() not in EXTENSIONS or not image_path.is_file():
            continue
        try:
            # Downloaded images use ``label__number.ext`` so one existing
            # OneDrive-writable folder can safely hold every reference class.
            label = image_path.stem.rsplit("__", 1)[0].replace("_", " ") if "__" in image_path.stem else image_path.parent.name.replace("_", " ")
            entries.append({
                "label": label,
                "file": image_path.relative_to(CATALOG_PATH.parent).as_posix(),
                "features": image_features(image_path.read_bytes()),
            })
        except Exception as error:
            print(f"Skipped {image_path.name}: {type(error).__name__}")
    GENERATED_CATALOG_PATH.write_text(json.dumps({"version": 1, "entries": entries}, indent=2), encoding="utf-8")
    print(f"Indexed {len(entries)} labelled reference images into {GENERATED_CATALOG_PATH}")


if __name__ == "__main__":
    main()
