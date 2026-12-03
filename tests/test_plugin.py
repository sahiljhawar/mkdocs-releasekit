from __future__ import annotations

import types

import pytest
from mkdocs.exceptions import ConfigurationError, PluginError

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


# Layout features


def test_layout_options_end_to_end(httpx_mock, github_payload):
    github_payload[0]["body"] = "## Breaking changes\n- gone"
    github_payload[0]["author"] = {
        "login": "octo",
        "html_url": "https://github.com/octo",
    }
    github_payload[0]["assets"] = [
        {
            "name": "a",
            "browser_download_url": "https://x/a",
            "size": 1,
            "download_count": 2,
        }
    ]
    mock_releases(httpx_mock, github_payload)
    p = make_plugin(
        github="https://github.com/a/b/releases",
        token="t",
        badges=True,
        show_author=True,
        show_assets=True,
        breaking_summary=True,
        group_by="major",
        collapse_older=1,
    )
    out = p.on_page_markdown("<!-- releasekit -->", Page, {}, [])
    assert out.startswith('<details class="danger" markdown="1">')
    assert "## 1.x" in out
    assert "### 1.0.0: A new hope" in out
    assert "<details" in out
    assert "@octo" in out


def test_site_is_configured_for_layout_features(tmp_path):
    config = {"markdown_extensions": ["toc"], "extra_css": []}
    p = plugin.ReleaseKitPlugin()
    errors, _ = p.load_config(
        {
            "cache": False,
            "breaking_summary": True,
            "group_by": "minor",
            "collapse_older": 0,
        }
    )
    assert not errors
    p.on_config(config)
    assert config["markdown_extensions"] == ["toc", "md_in_html"]
    assert config["extra_css"] == [plugin.CSS_URI]
    p.on_config(config)  # idempotent
    assert config["extra_css"] == [plugin.CSS_URI]

    config = types.SimpleNamespace(
        site_dir=str(tmp_path),
        use_directory_urls=True,
        plugins=types.SimpleNamespace(_current_plugin="releasekit"),
    )
    files = p.on_files([], config)
    assert files[0].src_uri == plugin.CSS_URI
    assert ".releasekit-badge" in files[0].content_string


def test_plain_config_adds_nothing():
    config = {"markdown_extensions": ["toc"], "extra_css": []}
    p = plugin.ReleaseKitPlugin()
    p.load_config({"cache": False, "markdown_renderer": "github"})
    p.on_config(config)
    # Only the alerts styling, needed by notes rendered by GitHub.
    assert config == {"markdown_extensions": ["toc"], "extra_css": [plugin.CSS_URI]}


def test_local_renderer_enables_admonitions_but_no_styles():
    config = {"markdown_extensions": ["toc"], "extra_css": []}
    p = plugin.ReleaseKitPlugin()
    p.load_config({"cache": False, "markdown_renderer": "local"})
    p.on_config(config)
    assert config == {"markdown_extensions": ["toc", "admonition"], "extra_css": []}
    assert p.on_files(["f"], {}) == ["f"]


def test_template_option(httpx_mock, github_payload, tmp_path):
    mock_releases(httpx_mock, github_payload)
    template = tmp_path / "release.md"
    template.write_text("{{ r.heading }} custom {{ r.version }}\n")
    p = make_plugin(
        github="https://github.com/a/b/releases", token="t", template=str(template)
    )
    out = p.on_page_markdown("<!-- releasekit -->", Page, {}, [])
    assert out.strip() == "## custom 1.0.0"


class TocPage:
    class file:
        src_uri = "changelog.md"

    toc = None


def test_toc_lists_release_note_headings(httpx_mock, github_payload, monkeypatch):
    from mkdocs.structure.toc import get_toc

    mock_releases(httpx_mock, github_payload)
    notes = "<h3>Features</h3><ul><li>a</li></ul><h4>Deep</h4>"
    monkeypatch.setattr(
        plugin.github_releases,
        "render_markdown",
        lambda *a, **k: notes + "\n<p>GHCHANGELOGSPLITMARKER0</p>",
    )
    p = make_plugin(
        github="https://github.com/a/b/releases",
        token="t",
        markdown_renderer="github",
        toc_depth=3,
    )
    page = TocPage()
    page.file = type("F", (), {"src_uri": "changelog.md"})
    md = p.on_page_markdown("<!-- releasekit -->", page, {}, [])
    assert "<!-- releasekit" not in md
    html = (
        '<h2 id="100-a-new-hope">1.0.0<a class="headerlink" href="#x">&para;</a></h2>'
        '<h3 id="release-1-0-0-features">Features<a class="headerlink" href="#y">&para;</a></h3>'
        '<h4 id="release-1-0-0-deep">Deep</h4>'
        '<h2 id="other">Unrelated</h2><h2 id="not-in-toc">x</h2><h2>No id</h2>'
    )
    page.toc = get_toc(
        [
            {"level": 2, "id": "100-a-new-hope", "name": "1.0.0", "children": []},
            {"level": 2, "id": "other", "name": "Unrelated", "children": []},
        ]
    )
    assert p.on_page_content(html, page, {}, []) == html
    first, other = page.toc.items
    assert [c.title for c in first.children] == ["Features"]
    assert first.children[0].children == []  # depth 4 is beyond toc_depth 3
    assert other.title == "Unrelated"

    # With the default depth, release notes stay out of the toc.
    p.config.toc_depth = 0
    p.on_page_content(html, page, {}, [])
    assert page.toc.items[0].children == []


def test_toc_untouched_on_other_pages():
    p = make_plugin()
    page = TocPage()
    page.toc = "unchanged"
    assert p.on_page_content("<h2 id='a'>a</h2>", page, {}, []) == "<h2 id='a'>a</h2>"
    assert page.toc == "unchanged"


# Selecting releases


def many_releases():
    def release(tag, date, prerelease=False):
        return {
            "name": tag,
            "body": f"notes of {tag}",
            "html_url": f"https://github.com/a/b/releases/tag/{tag}",
            "tag_name": tag,
            "published_at": date,
            "draft": False,
            "prerelease": prerelease,
        }

    return [
        release("v3.0.0b1", "2005-01-01", True),
        release("v2.1.0", "2004-01-01"),
        release("v2.0.0", "2003-01-01"),
        release("pkg-1.0.0", "2002-01-01"),
        release("v1.0.0", "2001-01-01"),
    ]


def titles(out):
    return [
        line[3:].split(":")[0].removeprefix("v")
        for line in out.splitlines()
        if line.startswith("## ")
    ]


def test_filter_options(httpx_mock):
    mock_releases(httpx_mock, many_releases())
    p = make_plugin(
        github="https://github.com/a/b/releases",
        token="t",
        exclude_tags=["^pkg-"],
        limit=3,
    )
    out = p.on_page_markdown("<!-- releasekit -->", Page, {}, [])
    assert titles(out) == ["3.0.0b1", "2.1.0", "2.0.0"]


def test_marker_overrides_the_filters(httpx_mock):
    mock_releases(httpx_mock, many_releases())
    p = make_plugin(github="https://github.com/a/b/releases", token="t", limit=5)
    md = (
        "<!-- releasekit limit=2 -->\n"
        "<!-- releasekit since=v2.0.0 until=2004-12-31 -->\n"
        '<!-- releasekit include-tags="^pkg-" -->\n'
        '<!-- releasekit exclude-tags="^pkg-|b1$" limit=1 -->'
    )
    out = p.on_page_markdown(md, Page, {}, [])
    assert titles(out) == [
        "3.0.0b1",
        "2.1.0",  # limit=2
        "2.1.0",
        "2.0.0",  # a range
        "pkg-1.0.0",  # include-tags
        "2.1.0",  # exclude-tags and limit
    ]


@pytest.mark.parametrize("marker", ["limit=0", "limit=many", "include-tags=("])
def test_invalid_filter_in_marker(marker):
    p = make_plugin(github="https://github.com/a/b/releases", token="t")
    with pytest.raises(PluginError):
        p.on_page_markdown(f"<!-- releasekit {marker} -->", Page, {}, [])


@pytest.mark.parametrize("marker", ["since=v9", "until=v9"])
def test_unknown_bound_in_marker(httpx_mock, marker):
    mock_releases(httpx_mock, many_releases())
    p = make_plugin(github="https://github.com/a/b/releases", token="t")
    with pytest.raises(PluginError, match="neither a date"):
        p.on_page_markdown(f"<!-- releasekit {marker} -->", Page, {}, [])


@pytest.mark.parametrize(
    "options",
    [
        {"limit": 0},
        {"include_tags": ["("]},
        {"exclude_tags": ["["]},
        {"breaking_keywords": ["*"]},
    ],
)
def test_invalid_filter_in_config(options):
    p = plugin.ReleaseKitPlugin()
    errors, _ = p.load_config({"cache": False, **options})
    assert not errors
    with pytest.raises(ConfigurationError, match="releasekit"):
        p.on_config({})


def test_only_shown_releases_are_rendered_by_github(httpx_mock, monkeypatch):
    mock_releases(httpx_mock, many_releases())
    sent = []

    def render_markdown(params, text, token):
        sent.append(text)
        return "<p>one</p>\n<p>GHCHANGELOGSPLITMARKER0</p>"

    monkeypatch.setattr(plugin.github_releases, "render_markdown", render_markdown)
    p = make_plugin(
        github="https://github.com/a/b/releases",
        token="t",
        markdown_renderer="github",
        limit=1,
    )
    p.on_page_markdown("<!-- releasekit -->", Page, {}, [])
    assert len(sent) == 1
    assert "notes of v3.0.0b1" in sent[0]
    assert "v2.1.0" not in sent[0]


def test_nothing_to_render_makes_no_markdown_call(httpx_mock):
    mock_releases(httpx_mock, many_releases())
    p = make_plugin(
        github="https://github.com/a/b/releases",
        token="t",
        markdown_renderer="github",
        include_tags=["nothing matches"],
    )
    out = p.on_page_markdown("<!-- releasekit -->", Page, {}, [])
    assert "No releases match" in out
    assert all("/markdown" not in str(r.url) for r in httpx_mock.get_requests())


def test_breaking_keywords_option(httpx_mock, github_payload):
    github_payload[0]["body"] = "- Rework the CLI (label: breaking-change)"
    mock_releases(httpx_mock, github_payload)
    p = make_plugin(
        github="https://github.com/a/b/releases",
        token="t",
        badges=True,
        breaking_keywords=["label: breaking-change"],
    )
    out = p.on_page_markdown("<!-- releasekit -->", Page, {}, [])
    assert "releasekit-badge-breaking" in out
