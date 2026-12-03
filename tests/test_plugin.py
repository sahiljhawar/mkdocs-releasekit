from __future__ import annotations

import pytest
from mkdocs.exceptions import PluginError

from mkdocs_releasekit import exceptions, plugin, render

URL = "https://api.github.com/repos/a/b/releases"


def mock_releases(httpx_mock, payload):
    httpx_mock.add_response(url=f"{URL}?per_page=100&page=1", json=payload)
    httpx_mock.add_response(url=f"{URL}?per_page=100&page=2", json=[])


def make_plugin(**options):
    options.setdefault("markdown_renderer", "local")
    # The disk cache has its own tests; elsewhere it would leak between tests.
    options.setdefault("cache", False)
    p = plugin.ReleaseKitPlugin()
    errors, _warnings = p.load_config(options)
    assert not errors, errors
    p.on_config({})
    return p


class Page:
    class file:
        src_path = "changelog.md"


def test_parse_marker_args():
    assert plugin.parse_marker_args(
        ' github="https://x/y/z" pypi=https://pypi.org/project/p'
    ) == {
        "github": "https://x/y/z",
        "pypi": "https://pypi.org/project/p",
    }
    assert plugin.parse_marker_args("") == {}
    with pytest.raises(exceptions.ChangelogError):
        plugin.parse_marker_args("bogus=1")
    with pytest.raises(exceptions.ChangelogError):
        plugin.parse_marker_args("novalue")


def test_on_page_markdown(httpx_mock, github_payload):
    mock_releases(httpx_mock, github_payload)
    p = make_plugin(github="https://github.com/a/b/releases", token="t")
    out = p.on_page_markdown("# C\n\n<!-- releasekit -->\nafter", Page, {}, [])
    assert "## 1.0.0: A new hope" in out
    assert "<!-- releasekit" not in out
    assert out.endswith("after")


def test_marker_overrides_and_cache(httpx_mock, github_payload):
    mock_releases(httpx_mock, github_payload)
    p = make_plugin(token="t")
    md = (
        "<!-- releasekit github=https://github.com/a/b/releases heading-level=3 -->\n"
        "<!-- releasekit github=https://github.com/a/b/releases -->"
    )
    out = p.on_page_markdown(md, Page, {}, [])
    assert "### 1.0.0: A new hope" in out
    assert "## 1.0.0: A new hope" in out
    assert len(httpx_mock.get_requests()) == 2  # two pages, fetched once


def test_no_marker_untouched():
    p = make_plugin()
    assert p.on_page_markdown("hello", Page, {}, []) == "hello"


def test_api_error_without_token_gives_notice(httpx_mock, monkeypatch):
    monkeypatch.setattr(plugin.credentials, "get_github_token", _no_token)
    httpx_mock.add_response(url=f"{URL}?per_page=100&page=1", status_code=403)
    p = make_plugin(github="https://github.com/a/b/releases")
    out = p.on_page_markdown(
        "<!-- releasekit changelog-url=https://x -->", Page, {}, []
    )
    assert "Changelog was not built" in out
    assert "https://x" in out


def test_api_error_with_token_raises(httpx_mock):
    httpx_mock.add_response(url=f"{URL}?per_page=100&page=1", status_code=500)
    p = make_plugin(github="https://github.com/a/b/releases", token="t")
    with pytest.raises(PluginError):
        p.on_page_markdown("<!-- releasekit -->", Page, {}, [])


def test_env_token(monkeypatch):
    monkeypatch.setenv("MKDOCS_RELEASEKIT_TOKEN", "envtok")
    assert make_plugin().config.token == "envtok"


def test_bad_marker_raises_plugin_error():
    with pytest.raises(PluginError):
        make_plugin().on_page_markdown("<!-- releasekit nope=1 -->", Page, {}, [])


def _no_token(host):
    raise exceptions.CouldNotExtract("none")


def _split_html(n):
    return "".join(
        f'<h2 dir="auto">Sub</h2>\n<p dir="auto">body{i}</p>\n\n'
        f'<p dir="auto">{render.SPLIT_TOKEN}{i}</p>\n'
        for i in range(n)
    )


def test_github_renderer(httpx_mock, github_payload):
    mock_releases(httpx_mock, github_payload)
    httpx_mock.add_response(
        method="POST", url="https://api.github.com/markdown", text=_split_html(1)
    )
    p = make_plugin(
        github="https://github.com/a/b/releases", token="t", markdown_renderer="github"
    )
    out = p.on_page_markdown("<!-- releasekit -->", Page, {}, [])
    assert '<h2 dir="auto" id="release-1-0-0-sub">Sub</h2>' in out
    assert "body0" in out
    assert "yay" not in out  # raw markdown body replaced by rendered HTML
    post = next(r for r in httpx_mock.get_requests() if r.method == "POST")
    import json

    sent = json.loads(post.content)
    assert sent["mode"] == "gfm"
    assert sent["context"] == "a/b"
    assert "yay" in sent["text"]
    assert post.headers["authorization"] == "token t"


def test_github_renderer_falls_back_to_local(httpx_mock, github_payload, caplog):
    mock_releases(httpx_mock, github_payload)
    httpx_mock.add_response(
        method="POST", url="https://api.github.com/markdown", status_code=403
    )
    p = make_plugin(
        github="https://github.com/a/b/releases", token="t", markdown_renderer="github"
    )
    out = p.on_page_markdown("<!-- releasekit -->", Page, {}, [])
    assert "yay" in out
    assert "falling back" in caplog.text


def test_github_renderer_bad_split_falls_back(httpx_mock, github_payload):
    mock_releases(httpx_mock, github_payload)
    httpx_mock.add_response(
        method="POST", url="https://api.github.com/markdown", text="<p>nope</p>"
    )
    p = make_plugin(
        github="https://github.com/a/b/releases", token="t", markdown_renderer="github"
    )
    assert "yay" in p.on_page_markdown("<!-- releasekit -->", Page, {}, [])


def test_github_renderer_skips_drafts_and_prereleases(httpx_mock, release_dict):
    draft = {**release_dict, "tag_name": "d", "draft": True}
    pre = {**release_dict, "tag_name": "p", "prerelease": True}
    mock_releases(httpx_mock, [release_dict, draft, pre])
    httpx_mock.add_response(
        method="POST", url="https://api.github.com/markdown", text=_split_html(1)
    )
    p = make_plugin(
        github="https://github.com/a/b/releases",
        token="t",
        markdown_renderer="github",
        include_prereleases=False,
    )
    out = p.on_page_markdown("<!-- releasekit -->", Page, {}, [])
    assert out.count("body0") == 1


def test_render_markdown_network_error(httpx_mock):
    import httpx

    httpx_mock.add_exception(httpx.ConnectError("boom"))
    params = plugin.urls.GitHubParams("github.com", "a", "b")
    with pytest.raises(exceptions.GitHubAPIError):
        plugin.github_releases.render_markdown(params, "x", None)


def test_no_github_and_no_remote(temp_git):
    p = make_plugin()
    with pytest.raises(PluginError, match="No GitHub release URL"):
        p.on_page_markdown("<!-- releasekit -->", Page, {}, [])


def test_not_a_git_repository(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    p = make_plugin()
    with pytest.raises(PluginError, match="Could not determine GitHub repository"):
        p.on_page_markdown("<!-- releasekit -->", Page, {}, [])


def test_repository_detected_from_remote(temp_git, httpx_mock, github_payload):
    import subprocess

    subprocess.run(
        ["git", "remote", "add", "origin", "https://github.com/a/b.git"],
        cwd=temp_git,
        check=True,
    )
    mock_releases(httpx_mock, github_payload)
    p = make_plugin(token="t")
    assert "A new hope" in p.on_page_markdown("<!-- releasekit -->", Page, {}, [])


def test_github_renderer_uses_credential_lookup(
    monkeypatch, httpx_mock, github_payload
):
    mock_releases(httpx_mock, github_payload)
    httpx_mock.add_response(
        method="POST", url="https://api.github.com/markdown", text=_split_html(1)
    )
    monkeypatch.setattr(plugin.credentials, "get_github_token", _no_token)
    p = make_plugin(
        github="https://github.com/a/b/releases", markdown_renderer="github"
    )
    out = p.on_page_markdown("<!-- releasekit -->", Page, {}, [])
    assert "body0" in out
    post = next(r for r in httpx_mock.get_requests() if r.method == "POST")
    assert "authorization" not in post.headers


def test_github_renderer_is_cached(httpx_mock, github_payload):
    mock_releases(httpx_mock, github_payload)
    httpx_mock.add_response(
        method="POST", url="https://api.github.com/markdown", text=_split_html(1)
    )
    p = make_plugin(
        github="https://github.com/a/b/releases", token="t", markdown_renderer="github"
    )
    md = "<!-- releasekit -->\n<!-- releasekit -->"
    assert p.on_page_markdown(md, Page, {}, []).count("body0") == 2
    assert len([r for r in httpx_mock.get_requests() if r.method == "POST"]) == 1


@pytest.mark.parametrize("level", ["x", "0", "6"])
def test_invalid_heading_level(level):
    p = make_plugin(github="https://github.com/a/b/releases", token="t")
    with pytest.raises(PluginError, match="Invalid heading-level"):
        p.on_page_markdown(f"<!-- releasekit heading-level={level} -->", Page, {}, [])


def test_heading_level_from_config(httpx_mock, github_payload):
    mock_releases(httpx_mock, github_payload)
    p = make_plugin(
        github="https://github.com/a/b/releases", token="t", heading_level=4
    )
    assert "#### 1.0.0" in p.on_page_markdown("<!-- releasekit -->", Page, {}, [])


def test_api_error_with_discovered_token_raises(httpx_mock, monkeypatch):
    # A token found by git or gh is still a token: no "missing token" notice.
    calls = []

    def found(host):
        calls.append(host)
        return "gho_found"

    monkeypatch.setattr(plugin.credentials, "get_github_token", found)
    # Failed fetches are not cached, so each build asks GitHub again.
    for _ in range(2):
        httpx_mock.add_response(url=f"{URL}?per_page=100&page=1", status_code=401)
    p = make_plugin(github="https://github.com/a/b/releases")
    with pytest.raises(PluginError, match="401"):
        p.on_page_markdown("<!-- releasekit -->", Page, {}, [])
    with pytest.raises(PluginError):
        p.on_page_markdown("<!-- releasekit -->", Page, {}, [])
    assert calls == ["github.com"]  # looked up once per host


def make_cached_plugin(tmp_path, **options):
    p = plugin.ReleaseKitPlugin()
    options.setdefault("markdown_renderer", "local")
    errors, _ = p.load_config(options)
    assert not errors, errors
    p.on_config({"config_file_path": str(tmp_path / "mkdocs.yml")})
    return p


def test_disk_cache_shared_between_builds(tmp_path, httpx_mock, github_payload):
    mock_releases(httpx_mock, github_payload)
    opts = {"github": "https://github.com/a/b/releases", "token": "t"}
    first = make_cached_plugin(tmp_path, **opts)
    assert "A new hope" in first.on_page_markdown("<!-- releasekit -->", Page, {}, [])
    assert (tmp_path / ".cache" / "releasekit" / "releases").is_dir()
    # A new plugin instance, like a `mkdocs serve` rebuild, makes no request.
    second = make_cached_plugin(tmp_path, **opts)
    assert "A new hope" in second.on_page_markdown("<!-- releasekit -->", Page, {}, [])
    assert len(httpx_mock.get_requests()) == 2  # the two pages of the first fetch


def test_disk_cache_for_rendered_notes(tmp_path, httpx_mock, github_payload):
    mock_releases(httpx_mock, github_payload)
    httpx_mock.add_response(
        method="POST", url="https://api.github.com/markdown", text=_split_html(1)
    )
    opts = {
        "github": "https://github.com/a/b/releases",
        "token": "t",
        "markdown_renderer": "github",
    }
    first = make_cached_plugin(tmp_path, **opts)
    assert "body0" in first.on_page_markdown("<!-- releasekit -->", Page, {}, [])
    second = make_cached_plugin(tmp_path, **opts)
    assert "body0" in second.on_page_markdown("<!-- releasekit -->", Page, {}, [])
    posts = [r for r in httpx_mock.get_requests() if r.method == "POST"]
    assert len(posts) == 1


def test_disk_cache_html_with_wrong_count_is_rerendered(
    tmp_path, httpx_mock, github_payload
):
    mock_releases(httpx_mock, github_payload)
    httpx_mock.add_response(
        method="POST", url="https://api.github.com/markdown", text=_split_html(1)
    )
    p = make_cached_plugin(
        tmp_path,
        github="https://github.com/a/b/releases",
        token="t",
        markdown_renderer="github",
        cache_ttl=0,
    )
    html_dir = tmp_path / ".cache" / "releasekit" / "html"
    html_dir.mkdir(parents=True)
    text = plugin.render.join_bodies(["yay"])
    key = plugin.cache.make_key("https://api.github.com", "a", "b", text)
    (html_dir / f"{key}.json").write_text('["one", "two"]')
    assert "body0" in p.on_page_markdown("<!-- releasekit -->", Page, {}, [])


def test_disk_cache_relative_to_cwd_without_config_path(
    tmp_path, monkeypatch, httpx_mock, github_payload
):
    monkeypatch.chdir(tmp_path)
    mock_releases(httpx_mock, github_payload)
    p = plugin.ReleaseKitPlugin()
    p.load_config(
        {
            "github": "https://github.com/a/b/releases",
            "token": "t",
            "markdown_renderer": "local",
        }
    )
    p.on_config({})
    p.on_page_markdown("<!-- releasekit -->", Page, {}, [])
    assert (tmp_path / ".cache" / "releasekit" / "releases").is_dir()


@pytest.mark.parametrize(
    "markdown",
    [
        "```markdown\n<!-- releasekit -->\n```",
        "~~~~\n<!-- releasekit -->\n~~~~\n",
        "  ```\n<!-- releasekit -->\n  ```",
        "```\n<!-- releasekit -->\n",  # unclosed fence runs to the end
        "Use `<!-- releasekit -->` in a page.",
        "Use ``a ` <!-- releasekit --> b`` in a page.",
    ],
)
def test_markers_in_code_are_left_alone(markdown):
    p = make_plugin()  # any fetch would fail: no repository is configured
    assert p.on_page_markdown(markdown, Page, {}, []) == markdown


def test_marker_after_code_is_replaced(httpx_mock, github_payload):
    mock_releases(httpx_mock, github_payload)
    p = make_plugin(github="https://github.com/a/b/releases", token="t")
    md = "```\n<!-- releasekit -->\n```\n\n`x` and `<!-- releasekit -->`\n\n<!-- releasekit -->\n"
    out = p.on_page_markdown(md, Page, {}, [])
    assert out.count("<!-- releasekit -->") == 2
    assert out.count("A new hope") == 1


def test_code_spans_ignores_inline_inside_fence():
    md = "```\n`a`\n```\n`b`"
    spans = plugin.code_spans(md)
    assert len(spans) == 2
