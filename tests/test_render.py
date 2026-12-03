from __future__ import annotations

import datetime

import pytest

from mkdocs_releasekit import exceptions, github_releases, render


def make_release(**kw):
    base = {
        "name": "A new hope",
        "description": "yay",
        "url": "https://example.com/r",
        "tag_name": "v1.0.0",
        "published_at": datetime.date(2000, 1, 1),
        "is_draft": False,
        "is_prerelease": False,
    }
    base.update(kw)
    return github_releases.Release(**base)


def test_render_release_basic():
    out = render.render_release(make_release(), pypi_name="pkg")
    assert out == (
        '<a id="release-1-0-0"></a>\n\n'
        "## 1.0.0: A new hope\n\n"
        "*Released on 2000-01-01 - [GitHub](https://example.com/r)"
        " - [PyPI](https://pypi.org/project/pkg/1.0.0/)*\n\n"
        "yay"
    )


def test_render_release_draft_skipped():
    assert render.render_release(make_release(is_draft=True)) is None


def test_render_release_no_body_no_name():
    out = render.render_release(make_release(name=None, description=None))
    assert out is not None
    assert "## 1.0.0\n" in out
    assert out.endswith("*")


def test_title_contains_version():
    assert render.get_release_title("Release 1.0.0", "v1.0.0") == "Release 1.0.0"


def test_prereleases_filtered():
    rels = [make_release(), make_release(tag_name="2.0.0b1", is_prerelease=True)]
    out = render.render_changelog(rels, include_prereleases=False)
    assert "2.0.0b1" not in out
    assert "1.0.0" in out


@pytest.mark.parametrize(
    ("body", "min_level", "expected"),
    [
        ("# A\ntext\n## B", 3, "### A\ntext\n#### B"),
        ("### A", 3, "### A"),
        ("#### A", 3, "#### A"),
        ("#nospace", 3, "#nospace"),
        ("```\n# comment\n```\n# A", 3, "```\n# comment\n```\n### A"),
        ("Title\n=====\ntext", 3, "### Title\ntext"),
        ("## A\n###### B", 4, "#### A\n###### B"),
        ("no headings", 3, "no headings"),
    ],
)
def test_demote_headings(body, min_level, expected):
    assert render.demote_headings(body, min_level) == expected


def test_pypi_name():
    assert render.extract_pypi_package_name(None) is None
    assert render.extract_pypi_package_name("https://pypi.org/project/x/") == "x"
    with pytest.raises(exceptions.ChangelogError):
        render.extract_pypi_package_name("https://example.com/x")


def test_no_token_notice():
    assert "here](https://x)" in render.no_token_notice("https://x")
    assert "Find the project" not in render.no_token_notice(None)


def test_demote_headings_mixed_fences():
    body = "~~~\n```\n# not a heading\n~~~\n# heading"
    assert (
        render.demote_headings(body, 3) == "~~~\n```\n# not a heading\n~~~\n### heading"
    )


def test_render_release_with_empty_rendered_body():
    out = render.render_release(make_release(), body_html="  ")
    assert out is not None
    assert out.endswith("*")


def test_split_html_roundtrip():
    html = (
        render.join_bodies(["a", "b"])
        .replace(f"{render.SPLIT_TOKEN}0", f"<p>{render.SPLIT_TOKEN}0</p>")
        .replace(f"{render.SPLIT_TOKEN}1", f"<p>{render.SPLIT_TOKEN}1</p>")
    )
    assert render.split_html(html, 2) == ["a", "b"]
    with pytest.raises(exceptions.ChangelogError):
        render.split_html(html, 3)


def test_clean_html_ids_deduplicated_and_blank_lines():
    html = (
        "<h2>Same</h2>\n\n<p>x</p>\n<h2><em>Same</em></h2>\n"
        "<pre>a\n\nb</pre>\n\n<p>y</p>"
    )
    out = render.clean_html(html, "p")
    assert 'id="p-same"' in out
    assert 'id="p-same-1"' in out
    assert "a\n\nb" in out
    assert "</h2>\n\n<p>x" not in out


def test_render_changelog_without_releases():
    assert "No releases" in render.render_changelog([])
    assert "No releases" in render.render_changelog(
        [make_release(is_prerelease=True)], include_prereleases=False
    )
