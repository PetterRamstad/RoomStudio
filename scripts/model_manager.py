from __future__ import annotations
import argparse, importlib.metadata, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env.local"

def load_env():
    try:
        from dotenv import load_dotenv
        load_dotenv(ENV_FILE)
        load_dotenv(ROOT / ".env")
    except Exception:
        pass

def candidate_roots():
    roots = []
    for env_name in ("MODEL_ROOT", "HF_HOME", "HUGGINGFACE_HUB_CACHE", "TRANSFORMERS_CACHE"):
        raw = os.getenv(env_name)
        if raw:
            roots.append(Path(raw).expanduser())
    home = Path.home()
    roots += [
        ROOT / "models", ROOT / "checkpoints", ROOT / "weights",
        home / ".cache" / "huggingface" / "hub",
        home / ".cache" / "torch" / "hub" / "checkpoints",
        Path("D:/AI/models"), Path("D:/SwarmUI/Models"), Path("D:/ComfyUI/models"),
        home / "SwarmUI" / "Models", home / "ComfyUI" / "models",
    ]
    seen = set()
    for p in roots:
        try: key = str(p.resolve()).lower()
        except Exception: key = str(p).lower()
        if key not in seen:
            seen.add(key)
            yield p

def find_existing(model):
    env_keys = {
        "grounding-dino-tiny": ("GROUNDING_DINO_CHECKPOINT", "GROUNDING_DINO_CONFIG"),
        "sam2.1-hiera-small": ("SAM2_CHECKPOINT", "SAM2_CONFIG"),
    }[model]
    for key in env_keys:
        value = os.getenv(key, "").strip()
        if value and Path(value).expanduser().exists():
            return Path(value).expanduser(), f"configured by {key}"
    keywords = {
        "grounding-dino-tiny": ("groundingdino", "grounding-dino", "grounding_dino"),
        "sam2.1-hiera-small": ("sam2.1-hiera-small", "sam2", "segment-anything-2"),
    }[model]
    extensions = {
        "grounding-dino-tiny": {".pth", ".pt", ".safetensors", ".onnx", ".yaml", ".yml"},
        "sam2.1-hiera-small": {".pt", ".pth", ".yaml", ".yml"},
    }[model]
    for root in candidate_roots():
        if not root.exists():
            continue
        # Search only model-relevant paths. Avoid printing/reading file contents.
        try:
            for path in root.rglob("*"):
                if path.is_file() and path.suffix.lower() in extensions and any(k in str(path).lower() for k in keywords):
                    return path, f"found under {root}"
        except (PermissionError, OSError):
            continue
    return None, None

def inventory():
    print("== Model and package inventory ==")
    for root in candidate_roots():
        if root.exists():
            print(f"[FOUND DIR] {root}")
            n = 0
            try:
                for p in root.rglob("*"):
                    if p.is_file() and p.suffix.lower() in {".safetensors", ".ckpt", ".pth", ".pt", ".onnx", ".yaml", ".yml", ".json"}:
                        print(f"  - {p}")
                        n += 1
                        if n >= 30:
                            print("  ... truncated at 30 files for this root")
                            break
            except (PermissionError, OSError):
                pass
    for package in ("torch", "transformers", "diffusers", "huggingface-hub", "segment-anything-2", "groundingdino-py"):
        try: print(f"[PACKAGE] {package}=={importlib.metadata.version(package)}")
        except importlib.metadata.PackageNotFoundError: print(f"[PACKAGE MISSING] {package}")
    print("\nInventory finds likely files/packages; it cannot guarantee compatibility. Smoke-test any existing checkpoint/config pairing before use.")

MODELS = {
    "grounding-dino-tiny": {
        "repo": "IDEA-Research/grounding-dino-tiny",
        "allow_patterns": ["*.pth", "*.safetensors", "*.yaml", "*.yml", "*.json", "*.txt"],
        "note": "Check the model card and required GroundingDINO config/checkpoint pairing."
    },
    "sam2.1-hiera-small": {
        "repo": "facebook/sam2.1-hiera-small",
        "allow_patterns": ["*.pt", "*.pth", "*.yaml", "*.yml", "*.json"],
        "note": "SAM 2 checkpoints and config files must match the installed SAM 2 code version."
    },
}

def install(model, force_download=False):
    existing, reason = find_existing(model)
    if existing and not force_download:
        print(f"[REUSE CANDIDATE] {existing}")
        print(f"Reason: {reason}")
        print("No duplicate download performed. Validate checkpoint/config compatibility and run a small inference smoke test.")
        print("To deliberately download a fresh copy, rerun with --force-download.")
        return
    from huggingface_hub import snapshot_download
    spec = MODELS[model]
    out = ROOT / "models" / model
    out.mkdir(parents=True, exist_ok=True)
    print(f"Requested model: {model}")
    print(f"Repository: {spec['repo']}")
    print(f"Destination: {out}")
    print("Downloading repository files matching: " + ", ".join(spec["allow_patterns"]))
    print("Note: " + spec["note"])
    path = snapshot_download(repo_id=spec["repo"], local_dir=str(out), allow_patterns=spec["allow_patterns"])
    print(f"Download complete: {path}")

def main():
    load_env()
    parser = argparse.ArgumentParser(description="Inventory local model files and optionally download supported checkpoints.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("inventory", help="Scan common folders and report installed ML packages.")
    p = sub.add_parser("install", help="Reuse likely existing checkpoints or explicitly download a supported model.")
    p.add_argument("--model", choices=sorted(MODELS), required=True)
    p.add_argument("--force-download", action="store_true", help="Download into the project models directory even if a likely existing checkpoint is found.")
    args = parser.parse_args()
    if args.command == "inventory": inventory()
    elif args.command == "install": install(args.model, args.force_download)

if __name__ == "__main__":
    try: main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        print("Check network access, Hugging Face authentication, repository access, and model license terms.", file=sys.stderr)
        raise
