"""Download the official CFPB resources used in this project.

The live structured export and the FOIA narratives archive are separate
official files. The script records sizes, SHA-256 hashes, source URLs and
timestamps in ``data/raw/download_manifest.json``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCES = ROOT / "configs" / "cfpb_sources.json"
DEFAULT_OUTPUT = ROOT / "data" / "raw"
HEADERS = {"User-Agent": "dsh-course-project/1.0 (academic use)"}


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def download_one(item: dict, output_dir: Path, retries: int = 5) -> dict:
    subdir = "narratives" if item["name"].startswith("CCDB_Export_") else ""
    dest = output_dir / subdir / item["name"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        sha = sha256_file(dest)
        if item.get("sha256") and sha.lower() != item["sha256"].lower():
            raise ValueError(f"Existing file hash mismatch for {dest}")
        print(f"[skip] {dest.name} ({dest.stat().st_size / 1e6:.1f} MB)", flush=True)
        return {
            "name": item["name"],
            "url": item["url"],
            "local_path": str(dest.relative_to(ROOT)),
            "size_bytes": dest.stat().st_size,
            "sha256": sha,
            "downloaded_at_utc": datetime.fromtimestamp(
                dest.stat().st_mtime, tz=timezone.utc
            ).isoformat(),
            "status": "existing",
        }

    partial = dest.with_suffix(dest.suffix + ".part")
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            print(f"[get ] {dest.name} attempt {attempt}/{retries}", flush=True)
            with requests.get(
                item["url"], stream=True, timeout=(30, 120), headers=HEADERS
            ) as response:
                response.raise_for_status()
                total = int(response.headers.get("content-length", 0))
                done = 0
                with partial.open("wb") as handle:
                    for chunk in response.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            handle.write(chunk)
                            done += len(chunk)
                if total and done != total:
                    raise IOError(f"incomplete download: {done} != {total}")
            os.replace(partial, dest)
            sha = sha256_file(dest)
            if item.get("sha256") and sha.lower() != item["sha256"].lower():
                raise ValueError(
                    f"Hash mismatch for {dest.name}: {sha} != {item['sha256']}"
                )
            print(f"[ok  ] {dest.name} ({dest.stat().st_size / 1e6:.1f} MB)", flush=True)
            return {
                "name": item["name"],
                "url": item["url"],
                "local_path": str(dest.relative_to(ROOT)),
                "size_bytes": dest.stat().st_size,
                "sha256": sha,
                "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
                "status": "downloaded",
            }
        except Exception as exc:  # noqa: BLE001 - retry any network/validation error
            last_error = exc
            print(f"[warn] {dest.name}: {exc}", flush=True)
            time.sleep(min(30, 2 * attempt))
    raise RuntimeError(f"Failed to download {item['url']}: {last_error}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sources", type=Path, default=DEFAULT_SOURCES)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--only", choices=["all", "structured", "narratives"], default="all")
    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)
    sources = json.loads(args.sources.read_text(encoding="utf-8"))
    items: list[dict] = []
    if args.only in ("all", "structured"):
        items.extend(sources["structured"])
    if args.only in ("all", "narratives"):
        items.extend(sources["narratives"])

    manifest_path = args.output_dir / "download_manifest.json"
    old: dict[str, dict] = {}
    if manifest_path.exists():
        try:
            old = {
                record["name"]: record
                for record in json.loads(manifest_path.read_text("utf-8")).get("files", [])
            }
        except Exception:  # noqa: BLE001
            old = {}

    results: list[dict] = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {
            pool.submit(download_one, item, args.output_dir): item for item in items
        }
        for future in as_completed(futures):
            results.append(future.result())
    for record in results:
        old[record["name"]] = record

    manifest = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "note": (
            "Official CFPB files. The live structured export and the FOIA narrative "
            "archive are separate sources joined on Complaint ID."
        ),
        "files": sorted(old.values(), key=lambda item: item["name"]),
    }
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"manifest: {manifest_path}", flush=True)


if __name__ == "__main__":
    main()
