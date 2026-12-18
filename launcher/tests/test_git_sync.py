"""Pruebas unitarias para sparse-checkout y fallback en git_sync.py."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import git_sync


def _make_completed(returncode: int = 0, stdout: str = "", stderr: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(args=["git"], returncode=returncode, stdout=stdout, stderr=stderr)


def test_clone_uses_sparse_checkout_for_kit_only(tmp_path: Path, monkeypatch: Any) -> None:
    calls: list[list[str]] = []

    def fake_run_git(args: list[str], cwd: Path | None = None, timeout: int = 90) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        if args[0] == "clone" and "--sparse" in args:
            target = Path(args[-1])
            (target / ".git").mkdir(parents=True, exist_ok=True)
            return _make_completed(0)
        if len(args) >= 4 and args[2] == "sparse-checkout" and args[3] == "set":
            target = Path(args[1])
            (target / "kit").mkdir(parents=True, exist_ok=True)
            (target / "kit" / "AGENTS.md").write_text("# Agents\n", encoding="utf-8")
            return _make_completed(0)
        if "rev-parse" in args:
            return _make_completed(0, stdout="abc1234\n")
        if "log" in args:
            return _make_completed(0, stdout="2026-12-18T10:00:00-05:00\n")
        return _make_completed(0)

    monkeypatch.setattr(git_sync, "run_git_command", fake_run_git)

    service = git_sync.GitSyncService(cache_root=tmp_path / "cache")
    result = service.sync("https://github.com/example/agent-workspace-kit.git")

    assert result["status"] == "synced"
    assert result["commit_hash"] == "abc1234"
    assert (service.repo_dir / "kit" / "AGENTS.md").is_file()
    assert not (service.repo_dir / "AgentKitLauncher-Setup.exe").exists()

    assert calls[0][:4] == ["clone", "--depth=1", "--filter=blob:none", "--sparse"]
    assert calls[1][2:] == ["sparse-checkout", "set", "kit"]


def test_clone_falls_back_when_filter_or_sparse_is_unsupported(tmp_path: Path, monkeypatch: Any) -> None:
    calls: list[list[str]] = []

    def fake_run_git(args: list[str], cwd: Path | None = None, timeout: int = 90) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        if args[0] == "clone" and "--filter=blob:none" in args:
            return _make_completed(128, stderr="fatal: filtering not recognized by server")
        if args[0] == "clone" and "--filter=blob:none" not in args:
            target = Path(args[-1])
            (target / ".git").mkdir(parents=True, exist_ok=True)
            (target / "kit").mkdir(parents=True, exist_ok=True)
            (target / "kit" / "AGENTS.md").write_text("# Agents\n", encoding="utf-8")
            return _make_completed(0)
        if "rev-parse" in args:
            return _make_completed(0, stdout="def5678\n")
        if "log" in args:
            return _make_completed(0, stdout="2026-12-18T10:05:00-05:00\n")
        return _make_completed(0)

    monkeypatch.setattr(git_sync, "run_git_command", fake_run_git)

    service = git_sync.GitSyncService(cache_root=tmp_path / "cache")
    result = service.sync("https://github.com/example/agent-workspace-kit.git")

    assert result["status"] == "synced"
    assert result["commit_hash"] == "def5678"
    assert any("--filter=blob:none" in cmd for cmd in calls)
    assert any(cmd[:3] == ["clone", "--depth=1", "--"] for cmd in calls)
