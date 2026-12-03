import pytest

from scripts import check


class FakeRun:
    def __init__(self, fail=()):
        self.fail = fail
        self.calls = []

    def __call__(self, cmd, cwd=None, env=None):
        self.calls.append((cmd, cwd, env))
        code = 1 if any(token in cmd for token in self.fail) else 0
        return type("Result", (), {"returncode": code})()


@pytest.fixture
def fake(monkeypatch):
    run = FakeRun()
    monkeypatch.setattr(check.subprocess, "run", run)
    monkeypatch.setattr(check, "preflight", lambda e2e: [])
    return run


def test_dry_run_runs_nothing(fake, capsys):
    assert check.main(["--dry-run"]) == 0
    out = capsys.readouterr().out
    assert fake.calls == []
    assert "compileall" in out and "pytest" in out and "build" in out
    assert "test:e2e" not in out


def test_all_steps_run_after_a_failure(fake, capsys):
    fake.fail = ("pytest",)
    assert check.main([]) == 1
    out = capsys.readouterr().out
    assert len(fake.calls) == 3
    assert out.count("FAIL") == 1 and out.count("PASS") == 2
    assert "FAIL  pytest" in out


@pytest.mark.parametrize("platform,exe", [("win32", "npm.cmd"), ("linux", "npm")])
def test_npm_executable_per_platform(fake, monkeypatch, platform, exe):
    monkeypatch.setattr(check.sys, "platform", platform)
    check.main([])
    assert fake.calls[2][0][0] == exe


def test_e2e_only_with_flag_and_sets_ci_for_that_step(fake, monkeypatch):
    monkeypatch.delenv("CI", raising=False)
    check.main([])
    assert not any("test:e2e" in cmd for cmd, _, _ in fake.calls)
    fake.calls.clear()
    check.main(["--e2e"])
    envs = {cmd[-1]: env for cmd, _, env in fake.calls}
    assert envs["test:e2e"]["CI"] == "1"
    assert "CI" not in envs["build"]


def test_missing_node_modules_exits_2(monkeypatch, tmp_path, capsys):
    run = FakeRun()
    monkeypatch.setattr(check.subprocess, "run", run)
    monkeypatch.setattr(check, "ROOT", tmp_path)
    assert check.main([]) == 2
    assert "npm ci" in capsys.readouterr().out
    assert run.calls == []


def test_chromium_hint_only_when_e2e_fails(fake, capsys):
    fake.fail = ("test:e2e",)
    assert check.main(["--e2e"]) == 1
    assert "playwright install chromium" in capsys.readouterr().out
    fake.fail = ()
    assert check.main(["--e2e"]) == 0
    assert "playwright install chromium" not in capsys.readouterr().out
