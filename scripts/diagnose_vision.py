#!/usr/bin/env python3
"""Print non-secret local vision environment and model diagnostics."""

from __future__ import annotations

import importlib.metadata
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env.local")
load_dotenv(ROOT / ".env")

from backend.services.vision import VisionService  # noqa: E402


def main() -> int:
    status = VisionService.status()
    print(f"pythonExecutable={sys.executable}")
    print(f"pythonVersion={sys.version.split()[0]}")
    for package in ("torch", "transformers", "huggingface_hub"):
        try:
            print(f"{package}={importlib.metadata.version(package)}")
        except importlib.metadata.PackageNotFoundError:
            print(f"{package}=missing")
    print(f"cudaAvailable={status['versions']['cudaAvailable']}")
    print(f"cudaRuntime={status['versions']['cuda']}")
    print(f"gpu={status['versions']['gpu']}")
    print(f"selectedDevice={VisionService._device()}")
    for model, path in status["resolvedModelPaths"].items():
        print(f"{model}Path={path}")
        print(f"{model}FilesReadable={status['modelFilesReadable'][model]}")
    print(f"state={status['state']}")
    return 0 if status["state"] in {"ready_for_smoke_test", "ready"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
