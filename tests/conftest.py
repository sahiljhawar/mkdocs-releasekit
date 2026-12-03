from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from mkdocs_releasekit import github_releases


@pytest.fixture
def release_dict():
    return {
        "name": "A new hope",
        "body": "yay",
        "html_url": "https://example.com",
        "tag_name": "1.0.0",
        "published_at": "2000-01-01",
        "created_at": "2000-01-01",
        "draft": False,
        "prerelease": False,
    }


@pytest.fixture
def release(release_dict):
    return github_releases.Release.from_rest(release_dict)


@pytest.fixture
def github_payload(release_dict):
    return [release_dict]


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.delenv("MKDOCS_RELEASEKIT_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)


@pytest.fixture
def temp_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Fixture to create a temporary git repository."""
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "--initial-branch=main"], cwd=repo, check=True)
    monkeypatch.chdir(repo)
    return repo
