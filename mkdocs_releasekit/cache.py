"""On-disk cache for GitHub API results, shared between builds.

Releases are cached for a limited time (they change when you publish or edit a
release). Rendered release notes are keyed by their exact Markdown content, so
they never go stale and need no expiry.

Cache keys are SHA-256 hashes, so tokens are never written to disk.
"""

from __future__ import annotations

import dataclasses
import datetime
import hashlib
import json
import logging
import os
import pathlib
import tempfile
import time
from typing import Any

from . import github_releases

log = logging.getLogger("mkdocs.plugins.releasekit")


def make_key(*parts: str | None) -> str:
    return hashlib.sha256("\0".join(p or "" for p in parts).encode()).hexdigest()


class DiskCache:
    def __init__(self, directory: pathlib.Path, ttl: int):
        self.directory = directory
        self.ttl = ttl

    def _path(self, kind: str, key: str) -> pathlib.Path:
        return self.directory / kind / f"{key}.json"

    def _read(self, path: pathlib.Path, ttl: int | None) -> Any:
        try:
            if ttl is not None and time.time() - path.stat().st_mtime >= ttl:
                return None
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def _write(self, path: pathlib.Path, payload: Any) -> None:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            # Write then rename, so a reader never sees a half-written file.
            fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(payload, f)
            os.replace(tmp, path)
        except OSError as exc:
            log.debug("Could not write cache file %s: %s", path, exc)

    def get_releases(self, key: str) -> list[github_releases.Release] | None:
        if self.ttl <= 0:
            return None
        data = self._read(self._path("releases", key), ttl=self.ttl)
        if data is None:
            return None
        try:
            return [
                github_releases.Release(
                    name=item["name"],
                    description=item["description"],
                    url=item["url"],
                    tag_name=item["tag_name"],
                    published_at=datetime.date.fromisoformat(item["published_at"]),
                    is_draft=item["is_draft"],
                    is_prerelease=item["is_prerelease"],
                    # Entries written by older versions lack these keys, which
                    # makes them a cache miss.
                    author=item["author"],
                    author_url=item["author_url"],
                    assets=[github_releases.Asset(**a) for a in item["assets"]],
                )
                for item in data
            ]
        except (KeyError, TypeError, ValueError):
            return None

    def set_releases(self, key: str, releases: list[github_releases.Release]) -> None:
        if self.ttl <= 0:
            return
        payload = [
            {**dataclasses.asdict(r), "published_at": r.published_at.isoformat()}
            for r in releases
        ]
        self._write(self._path("releases", key), payload)

    def get_html(self, key: str) -> list[str] | None:
        data = self._read(self._path("html", key), ttl=None)
        if isinstance(data, list) and all(isinstance(x, str) for x in data):
            return data
        return None

    def set_html(self, key: str, pieces: list[str]) -> None:
        self._write(self._path("html", key), pieces)
