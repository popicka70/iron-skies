#!/usr/bin/env python3
"""Download reference photographs from Wikimedia Commons for local art review.

The photos are reference-only: they are never committed to the repository
(the destination folder is git-ignored) and never shipped in the game. The
manifest written next to them records file, source URL, author and licence so
docs/art/aircraft-references.md can cite them accurately.

Usage:

    python3 tools/fetch_reference_photos.py \
        --query "Supermarine Spitfire Mk IX" --aircraft spitfire-mk9 --limit 24

Licences accepted: CC0, CC BY, CC BY-SA, public domain/mark, and IWM/NARA-style
"no known restrictions" are treated as reference-only with provenance kept.
Anything unclear is skipped.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from reference_paths import reference_dir  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "IronSkies-reference-fetch/1.0 (open-source flight sim; contact via repo)"

# Wikimedia asks clients for these widths and answers 429 to a series of original files
# (https://www.mediawiki.org/wiki/Common_thumbnail_sizes).
STANDARD_WIDTHS = (1280, 960, 500)
DOWNLOAD_PAUSE_S = 2.5

ALLOWED_LICENSE_MARKERS = (
    "cc0",
    "cc by",
    "cc-by",
    "cc-by-sa",
    "public domain",
    "publicdomain",
    "pd-",
    "no known restrictions",
    "fal",  # Free Art License
)


def api_get(params: dict) -> dict:
    url = API + "?" + urllib.parse.urlencode(params)
    for attempt in range(6):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.load(resp)
            if "error" not in data:
                return data
            # A busy search service answers 200 with an error: without this it looks like "no results".
            if attempt == 5:
                raise RuntimeError(f"Commons: {data['error'].get('info', data['error'])}")
            time.sleep(5 * (attempt + 1))
            continue
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and attempt < 5:
                time.sleep(5 * (attempt + 1))
                continue
            raise
    raise RuntimeError("unreachable")


def search_files(query: str, limit: int) -> list[str]:
    data = api_get({
        "action": "query",
        "list": "search",
        "srsearch": f"filetype:bitmap {query}",
        "srnamespace": "6",
        "srlimit": str(min(limit * 3, 100)),
        "format": "json",
    })
    return [hit["title"] for hit in data.get("query", {}).get("search", [])]


def image_info(titles: list[str]) -> list[dict]:
    out = []
    for i in range(0, len(titles), 20):
        chunk = titles[i:i + 20]
        data = api_get({
            "action": "query",
            "titles": "|".join(chunk),
            "prop": "imageinfo",
            "iiprop": "url|extmetadata|size|mime",
            "format": "json",
        })
        for page in data.get("query", {}).get("pages", {}).values():
            info = (page.get("imageinfo") or [None])[0]
            if not info:
                continue
            meta = info.get("extmetadata", {})
            license_short = (meta.get("LicenseShortName", {}) or {}).get("value", "")
            out.append({
                "title": page.get("title", ""),
                "url": info.get("url"),
                "width": info.get("width", 0),
                "height": info.get("height", 0),
                "mime": info.get("mime", ""),
                "license": license_short,
                "author": re.sub(r"<[^>]+>", "", (meta.get("Artist", {}) or {}).get("value", ""))[:200],
                "description": re.sub(r"<[^>]+>", "", (meta.get("ImageDescription", {}) or {}).get("value", ""))[:400],
                "descriptionurl": info.get("descriptionurl", ""),
            })
    return out


def thumbnail_url(info: dict) -> str:
    """Address of the largest standard thumbnail that is smaller than the original, else the original."""
    width = next((w for w in STANDARD_WIDTHS if w < info["width"]), None)
    if width is None:
        return info["url"]
    data = api_get({
        "action": "query", "titles": info["title"], "prop": "imageinfo",
        "iiprop": "url", "iiurlwidth": str(width), "format": "json",
    })
    page = next(iter(data["query"]["pages"].values()))
    return page["imageinfo"][0].get("thumburl") or info["url"]


def download(url: str, path: str) -> None:
    for attempt in range(5):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = resp.read()
            with open(path, "wb") as out:
                out.write(data)
            return
        except urllib.error.HTTPError as exc:
            if exc.code != 429 or attempt == 4:
                raise
            wait = exc.headers.get("Retry-After", "")
            time.sleep(max(int(wait) if wait.isdigit() else 0, 30 * (attempt + 1)))


def license_ok(name: str) -> bool:
    probe = name.lower()
    return any(marker in probe for marker in ALLOWED_LICENSE_MARKERS)


def safe_name(title: str) -> str:
    name = title.replace("File:", "").strip()
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name)
    return name[:180]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--query", required=True)
    parser.add_argument("--aircraft", required=True)
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--min-width", type=int, default=900)
    parser.add_argument(
        "--dest",
        default=None,
        help="Destination root (default: $IRON_SKIES_REFERENCE_DIR or reference-photos)",
    )
    args = parser.parse_args()

    dest_root = args.dest or str(reference_dir(ROOT))
    dest_dir = os.path.join(dest_root, "aircraft", args.aircraft)
    os.makedirs(dest_dir, exist_ok=True)
    manifest_path = os.path.join(dest_dir, "manifest.json")
    manifest = []
    if os.path.exists(manifest_path):
        with open(manifest_path) as f:
            manifest = json.load(f)
    have = {entry["title"] for entry in manifest}

    titles = search_files(args.query, args.limit * 2)
    infos = image_info(titles)
    picked = []
    for info in infos:
        if len(picked) >= args.limit:
            break
        if info["title"] in have:
            continue
        if info["mime"] not in ("image/jpeg", "image/png", "image/tiff"):
            continue
        if info["width"] < args.min_width:
            continue
        if not license_ok(info["license"]):
            continue
        picked.append(info)

    downloaded = 0
    for info in picked:
        filename = safe_name(info["title"])
        path = os.path.join(dest_dir, filename)
        try:
            info["url"] = thumbnail_url(info)
            download(info["url"], path)
        except Exception as exc:  # noqa: BLE001 - keep going, report at the end
            print(f"FAIL {info['title']}: {exc}", file=sys.stderr)
            continue
        info["file"] = filename
        manifest.append(info)
        downloaded += 1
        print(f"ok   [{info['license']}] {info['title']} -> {path}")
        time.sleep(DOWNLOAD_PAUSE_S)

    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)
    print(f"downloaded {downloaded} files; manifest at {manifest_path} ({len(manifest)} total)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
