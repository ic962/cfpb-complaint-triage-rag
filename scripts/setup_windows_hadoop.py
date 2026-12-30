"""Download small Hadoop Windows binaries needed by Spark's local mode.

Only required on Windows when ``HADOOP_HOME`` is unset or invalid.  The files
are third-party open-source binaries from the public winutils mirror; they are
placed under ``tools/hadoop/bin`` and are ignored by Git.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://raw.githubusercontent.com/cdarlint/winutils/master/hadoop-3.3.6/bin"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dest", type=Path, default=ROOT / "tools" / "hadoop" / "bin")
    args = parser.parse_args()
    args.dest.mkdir(parents=True, exist_ok=True)
    for name in ("winutils.exe", "hadoop.dll"):
        target = args.dest / name
        if target.exists() and target.stat().st_size > 0:
            print(f"exists: {target}")
            continue
        url = f"{BASE}/{name}"
        print(f"downloading {url}")
        response = requests.get(url, timeout=60)
        response.raise_for_status()
        target.write_bytes(response.content)
        print(f"wrote {target} ({target.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
