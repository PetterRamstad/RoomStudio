from __future__ import annotations

import argparse
import importlib.metadata
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_env() -> None:
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env.local")
        load_dotenv(ROOT / ".env")
    except Exception:
        pass


def inventory() -> int:
    sys.path.insert(0, str(ROOT))
    from backend.services.vision import VisionService

    status = VisionService.status()
    print("== Meta DINOv3 + dino.txt inventory ==")
    for name, path in status["resolvedModelPaths"].items():
        readable = status["modelFilesReadable"][name]
        print(f"[{'READY' if readable else 'MISSING'}] {name}: {path or '(not configured)'}")
    for package in ("torch", "numpy", "ftfy", "regex"):
        try:
            print(f"[PACKAGE] {package}=={importlib.metadata.version(package)}")
        except importlib.metadata.PackageNotFoundError:
            print(f"[PACKAGE MISSING] {package}")
    print(f"[DEVICE] {status['device']}")
    print(f"[CUDA] {status['versions']['cudaAvailable']} ({status['versions']['gpu']})")
    print(f"[STATE] {status['state']}")
    print("This checks local paths and package metadata only; it does not load weights or run inference.")
    return 0 if all(status["modelFilesReadable"].values()) else 2


def main() -> int:
    load_env()
    parser = argparse.ArgumentParser(description="Inspect local Meta DINOv3 model files.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("inventory", help="Check DINOv3 source, backbone, dino.txt head and vocabulary paths.")
    args = parser.parse_args()
    if args.command == "inventory":
        return inventory()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
