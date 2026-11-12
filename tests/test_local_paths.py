from backend.services.local_paths import resolve_local_path, to_wsl_path


def test_resolves_wsl_mount_to_windows_path(monkeypatch):
    monkeypatch.setattr("backend.services.local_paths._is_windows_host", lambda: True)
    assert str(resolve_local_path("/mnt/c/Users/test/model")) == r"C:\Users\test\model"


def test_converts_windows_path_for_wsl(monkeypatch):
    monkeypatch.setattr("backend.services.local_paths.os.name", "nt")
    assert to_wsl_path(r"C:\Users\test\model") == "/mnt/c/Users/test/model"
