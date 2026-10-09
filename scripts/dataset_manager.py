from __future__ import annotations
import argparse, json
from pathlib import Path
from datetime import datetime, timezone

def main():
    parser = argparse.ArgumentParser(description="Download a dataset from Hugging Face Hub only when explicitly requested.")
    parser.add_argument("--dataset-id", required=True, help="Dataset repository ID, e.g. owner/dataset-name")
    parser.add_argument("--output", default="data/external", help="Destination directory (default: data/external)")
    parser.add_argument("--config", default=None, help="Optional dataset configuration name")
    parser.add_argument("--split", default="train", help="Split to download (default: train)")
    parser.add_argument("--streaming", action="store_true", help="Iterate in streaming mode; does not persist a full local image directory automatically.")
    args = parser.parse_args()
    try:
        from datasets import load_dataset
    except ImportError as e:
        raise SystemExit("Install backend requirements first: pip install -r backend/requirements.txt") from e
    out = Path(args.output).resolve()
    out.mkdir(parents=True, exist_ok=True)
    print(f"Dataset: {args.dataset_id}")
    print("Before continuing, verify the dataset card, license, attribution requirements, privacy terms, and expected disk size.")
    kwargs = {"split": args.split, "streaming": args.streaming}
    if args.config: kwargs["name"] = args.config
    ds = load_dataset(args.dataset_id, **kwargs)
    if args.streaming:
        print("Streaming mode selected. This validates access and yields records but does not save a complete image dataset.")
        first = next(iter(ds), None)
        print("First record keys:", list(first.keys()) if isinstance(first, dict) else "No records")
    else:
        # Persist Arrow dataset cache to a dedicated directory, not into Git.
        target = out / args.dataset_id.replace("/", "__")
        ds.save_to_disk(str(target))
        manifest = {
            "dataset_id": args.dataset_id, "config": args.config, "split": args.split,
            "path": str(target), "created_utc": datetime.now(timezone.utc).isoformat(),
            "note": "Review the upstream dataset card and license before use or redistribution."
        }
        (target / "dataset-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        print(f"Dataset saved to: {target}")
if __name__ == "__main__": main()
