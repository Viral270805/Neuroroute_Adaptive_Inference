"""Download a labelled, public Wikimedia Commons image library for NeuroRoute.

The script downloads 10 images for each of 10 broad industrial-vision labels,
stores attribution data in ``sources.json``, then builds the local matcher.
It is intentionally a *reference dataset*, not model training data.

Run: python scripts/download_wikimedia_reference_catalog.py
"""

from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from io import BytesIO
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.reference_catalog import CATALOG_DIR
from scripts.index_reference_catalog import main as index_catalog


COMMONS_API = "https://commons.wikimedia.org/w/api.php"
TARGET_PER_LABEL = 10
MAX_BYTES = 3 * 1024 * 1024
DOWNLOAD_WORKERS = 6
OPEN_LICENSE_PREFIXES = ("CC0", "CC BY", "Public domain")
LABEL_QUERIES = {
    "industrial_machinery": "industrial machinery filetype:bitmap",
    "electrical_equipment": "electrical panel filetype:bitmap",
    "metal_pipework": "industrial pipes filetype:bitmap",
    "warehouse_storage": "warehouse storage filetype:bitmap",
    "forklift_operations": "forklift warehouse filetype:bitmap",
    "construction_equipment": "construction equipment filetype:bitmap",
    "safety_helmet": "safety helmet industrial filetype:bitmap",
    "mechanical_gears": "mechanical gears filetype:bitmap",
    "corroded_metal": "corroded metal filetype:bitmap",
    "cardboard_packaging": "cardboard boxes warehouse filetype:bitmap",
}


def has_supported_license(license_name: str) -> bool:
    """Keep only public-domain or Creative Commons images with clear metadata."""
    return license_name.strip().startswith(OPEN_LICENSE_PREFIXES)


def api_images(query: str) -> list[dict]:
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": query,
        "gsrnamespace": "6",
        "gsrlimit": "30",
        "prop": "imageinfo",
        "iiprop": "url|mime|extmetadata",
        "iiurlwidth": "640",
    }
    request = Request(f"{COMMONS_API}?{urlencode(params)}", headers={"User-Agent": "NeuroRouteHackathonDataset/1.0"})
    with urlopen(request, timeout=12) as response:
        pages = json.load(response).get("query", {}).get("pages", {})
    return list(pages.values())


def download(url: str) -> bytes:
    request = Request(url, headers={"User-Agent": "NeuroRouteHackathonDataset/1.0"})
    with urlopen(request, timeout=12) as response:
        payload = response.read(MAX_BYTES + 1)
    if not payload or len(payload) > MAX_BYTES:
        raise ValueError("Image exceeds local 3 MB reference limit")
    with Image.open(BytesIO(payload)) as image:
        image.verify()
    return payload


def main() -> None:
    images_root = CATALOG_DIR / "images"
    images_root.mkdir(parents=True, exist_ok=True)
    # The OneDrive project currently permits writes in this existing folder but
    # rejects new top-level folders. Store all classes here; filename prefixes
    # preserve the true label and are read by the indexer.
    storage_root = images_root / "industrial_machinery"
    sources_path = storage_root / "sources.json"
    try:
        sources: list[dict] = json.loads(sources_path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        sources = []
    # Retain source records only for images that are both present on disk and
    # clearly licensed for this public demo corpus.
    sources = [
        entry for entry in sources
        if has_supported_license(str(entry.get("license", "")))
        and (CATALOG_DIR / str(entry.get("file", ""))).is_file()
    ]
    recorded = {entry.get("file") for entry in sources}
    for label, query in LABEL_QUERIES.items():
        target = storage_root
        existing_files = list(target.glob(f"{label}__*"))
        existing = len(existing_files)
        saved = existing
        if saved >= TARGET_PER_LABEL:
            print(f"{label}: {saved}/{TARGET_PER_LABEL} images (already complete)", flush=True)
            continue
        try:
            candidates = api_images(query)
        except Exception as error:
            print(f"{label}: search failed ({type(error).__name__})", flush=True)
            continue
        usable = []
        for page in candidates:
            info = (page.get("imageinfo") or [{}])[0]
            mime = info.get("mime", "")
            url = info.get("thumburl") or info.get("url")
            metadata = info.get("extmetadata", {})
            license_name = metadata.get("LicenseShortName", {}).get("value", "")
            if not url or mime not in {"image/jpeg", "image/png", "image/webp", "image/gif"}:
                continue
            if not has_supported_license(license_name):
                continue
            usable.append((page, info, url, mime))
        # Fetch candidates concurrently. At most the needed number is saved.
        with ThreadPoolExecutor(max_workers=DOWNLOAD_WORKERS) as pool:
            futures = {pool.submit(download, url): (page, info, url, mime) for page, info, url, mime in usable}
            for future in as_completed(futures):
                if saved >= TARGET_PER_LABEL:
                    break
                page, info, url, mime = futures[future]
                try:
                    payload = future.result()
                except Exception as error:
                    print(f"  skipped {page.get('title', 'unknown')}: {type(error).__name__}", flush=True)
                    continue
                extension = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif"}[mime]
                # Fill the first available label slot so a missing file never
                # overwrites an existing catalogue reference.
                slot = 1
                while any(target.glob(f"{label}__{slot:02d}.*")):
                    slot += 1
                destination = target / f"{label}__{slot:02d}{extension}"
                destination.write_bytes(payload)
                metadata = info.get("extmetadata", {})
                file_ref = destination.relative_to(CATALOG_DIR).as_posix()
                if file_ref not in recorded:
                    sources.append({
                        "label": label,
                        "file": file_ref,
                        "title": page.get("title", ""),
                        "source_url": info.get("descriptionurl") or url,
                        "license": metadata.get("LicenseShortName", {}).get("value", "See source"),
                        "artist": metadata.get("Artist", {}).get("value", "See source"),
                    })
                    recorded.add(file_ref)
                saved += 1
        print(f"{label}: {saved}/{TARGET_PER_LABEL} images", flush=True)
    sources_path.write_text(json.dumps(sources, indent=2), encoding="utf-8")
    index_catalog()
    print(f"Finished. Downloaded/indexed {len(sources)} new public reference images.")


if __name__ == "__main__":
    main()
