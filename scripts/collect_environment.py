"""Record the tested local runtime for the report's reproducibility section."""

from __future__ import annotations

import json
import platform
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(cmd: list[str]) -> str:
    try:
        return subprocess.check_output(cmd, text=True, stderr=subprocess.STDOUT, timeout=20).strip()
    except Exception as exc:  # noqa: BLE001
        return f"unavailable: {exc}"


def main() -> None:
    info = {
        "os": platform.platform(),
        "python": platform.python_version(),
        "java_default": run(["java", "-version"]).splitlines()[0]
        if run(["java", "-version"])
        else None,
        "java_for_spark": run(
            [
                r"C:\Program Files\Microsoft\jdk-17.0.8.7-hotspot\bin\java.exe",
                "-version",
            ]
        ).splitlines()[0],
        "torch": run([str(ROOT / ".venv" / "Scripts" / "python.exe"), "-c", "import torch; print(torch.__version__, torch.cuda.is_available())"]),
        "nvidia_smi": run(["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"]),
        "pyspark": run([str(ROOT / ".venv" / "Scripts" / "python.exe"), "-c", "import pyspark; print(pyspark.__version__)"]),
    }
    out = ROOT / "artifacts" / "metrics" / "environment.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(info, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
