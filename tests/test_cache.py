from __future__ import annotations

import datetime
import json
import os
import time

from mkdocs_releasekit import cache, github_releases


def make_release(tag="1.0.0"):
    return github_releases.Release(
        name="N",
        description="body",
        url="https://example.com",
        tag_name=tag,
        published_at=datetime.date(2020, 1, 2),
        is_draft=False,
        is_prerelease=True,
    )


def test_make_key_hides_inputs():
    key = cache.make_key("https://api.github.com/x", "secret-token")
    assert len(key) == 64
    assert "secret" not in key
    assert key != cache.make_key("https://api.github.com/x", None)


def test_releases_roundtrip(tmp_path):
    disk = cache.DiskCache(tmp_path, ttl=600)
    releases = [make_release("1.0.0"), make_release("2.0.0")]
    disk.set_releases("k", releases)
    assert disk.get_releases("k") == releases
    assert disk.get_releases("other") is None


def test_releases_expire(tmp_path):
    disk = cache.DiskCache(tmp_path, ttl=600)
    disk.set_releases("k", [make_release()])
    path = tmp_path / "releases" / "k.json"
    old = time.time() - 601
    os.utime(path, (old, old))
    assert disk.get_releases("k") is None


def test_releases_disabled_with_zero_ttl(tmp_path):
    disk = cache.DiskCache(tmp_path, ttl=0)
    disk.set_releases("k", [make_release()])
    assert not (tmp_path / "releases").exists()
    assert disk.get_releases("k") is None


def test_corrupt_files_are_ignored(tmp_path):
    disk = cache.DiskCache(tmp_path, ttl=600)
    (tmp_path / "releases").mkdir()
    (tmp_path / "releases" / "bad.json").write_text("{not json")
    (tmp_path / "releases" / "wrong.json").write_text('[{"name": "x"}]')
    assert disk.get_releases("bad") is None
    assert disk.get_releases("wrong") is None


def test_html_roundtrip_and_validation(tmp_path):
    disk = cache.DiskCache(tmp_path, ttl=0)  # html ignores the ttl
    disk.set_html("k", ["<p>a</p>", "<p>b</p>"])
    assert disk.get_html("k") == ["<p>a</p>", "<p>b</p>"]
    (tmp_path / "html" / "bad.json").write_text('{"a": 1}')
    assert disk.get_html("bad") is None
    assert disk.get_html("missing") is None


def test_write_failure_is_not_fatal(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    disk = cache.DiskCache(blocker, ttl=600)  # a file where a folder should be
    disk.set_releases("k", [make_release()])
    disk.set_html("k", ["x"])
    assert disk.get_releases("k") is None


def test_assets_and_author_roundtrip(tmp_path):
    release = make_release()
    release.author = "octo"
    release.author_url = "https://github.com/octo"
    release.assets = [
        github_releases.Asset("a", "https://x/a", size=3, download_count=4)
    ]
    disk = cache.DiskCache(tmp_path, ttl=60)
    disk.set_releases("k", [release])
    assert disk.get_releases("k") == [release]


def test_old_cache_entries_are_a_miss(tmp_path):
    disk = cache.DiskCache(tmp_path, ttl=60)
    path = tmp_path / "releases" / "k.json"
    path.parent.mkdir(parents=True)
    old = {
        "name": None,
        "description": None,
        "url": "u",
        "tag_name": "v1",
        "published_at": "2000-01-01",
        "is_draft": False,
        "is_prerelease": False,
    }
    path.write_text(json.dumps([old]))
    assert disk.get_releases("k") is None
