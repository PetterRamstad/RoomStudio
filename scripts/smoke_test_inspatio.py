#!/usr/bin/env python3
"""Opt-in InSpatio GPU smoke test against a running RoomStudio API."""

from __future__ import annotations

import argparse
import base64
import mimetypes
import os
import json
import sys
import time
from pathlib import Path

import httpx


def image_data_url(path: Path) -> str:
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    if mime not in {"image/png", "image/jpeg", "image/webp"}:
        raise ValueError("Input image must be PNG, JPEG or WebP.")
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--trajectory", choices=("orbit", "zoom", "static"), default="orbit")
    parser.add_argument("--room-type", default="Living room")
    parser.add_argument("--api-base", default="http://127.0.0.1:8000")
    parser.add_argument("--timeout", type=float, default=1800)
    parser.add_argument("--output", type=Path, default=Path("outputs/inspatio-smoke-test.mp4"))
    args = parser.parse_args()

    if not args.image.is_file():
        parser.error(f"Image does not exist: {args.image}")
    if not (1 <= args.timeout <= 7200):
        parser.error("--timeout must be between 1 and 7200 seconds.")
    base = args.api_base.rstrip("/")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()

    try:
        token = os.getenv("ROOMSTUDIO_API_TOKEN", "").strip()
        headers = {"Authorization": "Bearer " + token} if token else {}
        with httpx.Client(timeout=httpx.Timeout(60.0, connect=5.0), headers=headers) as client:
            status_response = client.get(base + "/api/spatial/inspatio/status")
            status_response.raise_for_status()
            status = status_response.json()
            if not status.get("ready"):
                print(json.dumps({"result": "not_ready", "status": status}, indent=2), file=sys.stderr)
                return 2

            submit = client.post(base + "/api/spatial/inspatio/jobs", json={
                "sourceImage": image_data_url(args.image),
                "trajectory": args.trajectory,
                "roomType": args.room_type,
            })
            submit.raise_for_status()
            job = submit.json()
            job_id = job["jobId"]
            print(f"Queued InSpatio job {job_id} for room {job.get('roomId')}; trajectory={args.trajectory}")

            while time.monotonic() - started < args.timeout:
                response = client.get(base + f"/api/spatial/inspatio/jobs/{job_id}")
                response.raise_for_status()
                current = response.json()
                state = current.get("state")
                print(f"state={state}, elapsed={current.get('elapsedSeconds')}, attempt={current.get('attempts')}")
                if state == "completed":
                    result = client.get(base + f"/api/spatial/inspatio/jobs/{job_id}/result",
                                        timeout=httpx.Timeout(180.0, connect=5.0))
                    result.raise_for_status()
                    args.output.write_bytes(result.content)
                    print(f"result=completed; video={args.output.resolve()}; bytes={len(result.content)}")
                    return 0
                if state == "failed":
                    print(f"result=failed; error={current.get('error')}; logTail={current.get('logTail')}", file=sys.stderr)
                    print(f"To retry the same record after fixing the issue: POST {base}/api/spatial/inspatio/jobs/{job_id}/retry", file=sys.stderr)
                    return 1
                time.sleep(2)

            print(
                f"Timed out waiting for {job_id}. The job may still be running; poll "
                f"{base}/api/spatial/inspatio/jobs/{job_id} before submitting another job.",
                file=sys.stderr,
            )
            return 3
    except httpx.HTTPStatusError as exc:
        print(f"RoomStudio API returned HTTP {exc.response.status_code}: {exc.response.text[:2000]}", file=sys.stderr)
        return 1
    except (httpx.HTTPError, OSError, ValueError, KeyError) as exc:
        print(f"InSpatio smoke test failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
