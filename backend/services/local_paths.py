from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path


_WSL_MOUNT = re.compile(r"^/mnt/([a-zA-Z])(?:/(.*))?$")


def _is_windows_host() -> bool:
    """Isolate host detection so tests do not mutate pathlib's global os.name."""
    return os.name == "nt"


def resolve_local_path(raw: str | os.PathLike[str] | None) -> Path | None:
    """Resolve Windows paths and WSL /mnt/<drive> paths for the current host."""
    if raw is None:
        return None
    value = os.fspath(raw).strip()
    if not value:
        return None
    match = _WSL_MOUNT.match(value.replace("\\", "/"))
    if match and _is_windows_host():
        drive, remainder = match.groups()
        windows_remainder = (remainder or "").replace("/", "\\")
        return Path(f"{drive.upper()}:\\{windows_remainder}")
    return Path(value).expanduser()


def is_wsl_path(raw: str | os.PathLike[str] | None) -> bool:
    value = os.fspath(raw).strip() if raw is not None else ""
    return _is_windows_host() and value.startswith("/")


def interpreter_available(raw: str | os.PathLike[str] | None) -> bool:
    if raw is None or not os.fspath(raw).strip():
        return False
    value = os.fspath(raw).strip()
    if is_wsl_path(value):
        if shutil.which("wsl.exe") is None:
            return False
        try:
            result = subprocess.run(
                ["wsl.exe", "-e", "test", "-x", value],
                capture_output=True,
                timeout=30,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return False
        return result.returncode == 0
    path = resolve_local_path(value)
    return bool(path and path.is_file())


def to_wsl_path(path: str | os.PathLike[str]) -> str:
    value = os.fspath(path).replace("\\", "/")
    if _is_windows_host():
        drive_match = re.match(r"^([a-zA-Z]):/(.*)$", value)
        if drive_match:
            return f"/mnt/{drive_match.group(1).lower()}/{drive_match.group(2)}"
    return value


def interpreter_command(raw: str | os.PathLike[str]) -> tuple[list[str], bool]:
    value = os.fspath(raw).strip()
    if is_wsl_path(value):
        return ["wsl.exe", "-e", value], True
    path = resolve_local_path(value)
    if path is None:
        raise ValueError("InSpatio interpreter path is empty.")
    return [str(path)], False

