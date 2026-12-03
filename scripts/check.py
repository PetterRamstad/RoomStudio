"""One-command check: the same steps as CI, plus optional Playwright E2E.

Run it with the project virtualenv Python (see the README section "Check everything").
It never installs anything.

Exit codes: 0 all steps passed, 1 at least one step failed, 2 preflight failed.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _cmd(*args: str) -> list[str]:
    exe = "npm.cmd" if args[0] == "npm" and sys.platform == "win32" else args[0]
    return [exe, *args[1:]]


def steps(e2e: bool) -> list[tuple[str, list[str], dict[str, str]]]:
    py = sys.executable
    out = [
        ("compileall", [py, "-m", "compileall", "-q", "backend", "scripts"], {}),
        ("pytest", [py, "-m", "pytest", "-q"], {}),
        ("frontend build", _cmd("npm", "run", "build"), {}),
    ]
    if e2e:
        out.append(("e2e", _cmd("npm", "run", "test:e2e"), {"CI": "1"}))
    return out


def preflight(e2e: bool) -> list[str]:
    bad = []
    if not (ROOT / "node_modules").is_dir():
        bad.append("node_modules missing: run `npm ci`")
    if shutil.which("npm") is None:
        bad.append("npm not found: install Node.js 20+")
    if importlib.util.find_spec("pytest") is None:
        bad.append("pytest not importable: launch with the project venv Python (see README setup)")
    if e2e and not (ROOT / "node_modules" / "@playwright" / "test").is_dir():
        bad.append("@playwright/test missing: run `npm ci`")
    return bad


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run compileall, pytest and the frontend build, like CI.",
        epilog="--e2e also runs `npm run test:e2e` with CI=1 for that step only: "
        "no reuse of a server already on 127.0.0.1:5173, one retry per flaky test "
        "(a retried pass is not flagged), and test.only fails the run.",
    )
    parser.add_argument("--e2e", action="store_true", help="also run the Playwright tests")
    parser.add_argument("--dry-run", action="store_true", help="print the commands, run nothing")
    args = parser.parse_args(argv)

    if not args.dry_run:
        bad = preflight(args.e2e)
        if bad:
            print("\n".join("PREFLIGHT: " + b for b in bad))
            return 2

    results = []
    for name, cmd, extra in steps(args.e2e):
        print("$ " + " ".join(cmd), flush=True)  # flush before the child writes
        if args.dry_run:
            continue
        code = subprocess.run(cmd, cwd=ROOT, env={**os.environ, **extra}).returncode
        results.append((name, code))

    for name, code in results:
        print(f"{'PASS' if code == 0 else 'FAIL'}  {name}")
        if name == "e2e" and code:
            print(
                "  One possible cause: Chromium is missing (npx playwright install chromium, "
                "a one-time download the owner decides) or 127.0.0.1:5173 is already in use."
            )
    return 1 if any(code for _, code in results) else 0


if __name__ == "__main__":
    sys.exit(main())
