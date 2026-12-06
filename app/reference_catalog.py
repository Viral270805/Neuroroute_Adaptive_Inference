"""Local visual-reference matching for a curated demo library.

This is deliberately a reference matcher, not a trained recognition model.
It uses a difference hash, average colour, and aspect ratio so it only names a
label when an uploaded image is sufficiently similar to a labelled reference.
"""

from __future__ import annotations

import json
import math
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, ImageStat


CATALOG_DIR = Path(__file__).resolve().parent.parent / "data" / "reference_catalog"
CATALOG_PATH = CATALOG_DIR / "catalog.json"
# OneDrive can block root-level generated files. Keep the runtime index beside
# its image corpus, which is also the only directory the downloader writes to.
GENERATED_CATALOG_PATH = CATALOG_DIR / "images" / "industrial_machinery" / "catalog.generated.json"


def image_features(raw: bytes) -> dict[str, Any]:
    with Image.open(BytesIO(raw)) as source:
        rgb = source.convert("RGB")
        width, height = rgb.size
        thumb = rgb.resize((9, 8))
        grayscale = thumb.convert("L")
        pixels = list(grayscale.get_flattened_data())
        bits = "".join(
            "1" if pixels[row * 9 + column] > pixels[row * 9 + column + 1] else "0"
            for row in range(8)
            for column in range(8)
        )
        mean = ImageStat.Stat(rgb.resize((80, 80))).mean
        return {
            "hash": bits,
            "mean_rgb": [round(value, 2) for value in mean],
            "aspect_ratio": round(width / max(height, 1), 5),
        }


def _hamming(first: str, second: str) -> float:
    return sum(left != right for left, right in zip(first, second)) / max(len(first), 1)


def _score(query: dict[str, Any], reference: dict[str, Any]) -> float:
    hash_distance = _hamming(query["hash"], reference["hash"])
    colour_distance = math.sqrt(sum((a - b) ** 2 for a, b in zip(query["mean_rgb"], reference["mean_rgb"]))) / 441.67
    aspect_distance = min(abs(query["aspect_ratio"] - reference["aspect_ratio"]) / 2, 1)
    return max(0.0, 1 - (0.84 * hash_distance + 0.1 * colour_distance + 0.06 * aspect_distance))


def match_reference(raw: bytes) -> dict[str, Any] | None:
    """Return only high-confidence local reference matches.

    A threshold of 0.91 prevents the app from assigning a known label to a
    broadly similar but unseen image.
    """
    active_catalog = GENERATED_CATALOG_PATH if GENERATED_CATALOG_PATH.exists() else CATALOG_PATH
    if not active_catalog.exists():
        return None
    catalog = json.loads(active_catalog.read_text(encoding="utf-8"))
    entries = catalog.get("entries", [])
    if not entries:
        return {"label": None, "confidence": None, "catalog_size": 0}
    query = image_features(raw)
    best = max(entries, key=lambda entry: _score(query, entry["features"]))
    confidence = round(_score(query, best["features"]), 3)
    return {
        "label": best["label"] if confidence >= 0.91 else None,
        "confidence": confidence if confidence >= 0.91 else None,
        "catalog_size": len(entries),
    }
