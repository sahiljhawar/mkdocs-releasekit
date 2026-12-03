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


# Layout features


def test_extract_breaking_from_heading_and_bullets():
    notes = (
        "## Features\n- nice\n\n"
        "## Breaking changes\n- first\n  continued\n- second\n\n"
        "## Other\n- **BREAKING** third\n- feat(api)!: fourth\n- fine\n"
        "```\n## Breaking inside code\n- not me\n```\n"
    )
    assert render.extract_breaking(notes) == [
        "first continued",
        "second",
        "**BREAKING** third",
        "feat(api)!: fourth",
    ]


def test_extract_breaking_plain_paragraph_and_empty():
    assert render.extract_breaking("### Breaking\nRenamed everything.\n") == [
        "Renamed everything."
    ]
    assert render.extract_breaking(None) == []
    assert render.extract_breaking("## Fixes\n- a\n") == []


def test_compare_url_and_human_size():
    url = "https://github.com/o/r/releases/tag/v2"
    assert (
        render.compare_url(url, "v1", "v2") == "https://github.com/o/r/compare/v1...v2"
    )
    assert render.human_size(10) == "10 B"
    assert render.human_size(2048) == "2.0 KB"
    assert render.human_size(5 * 1024**3) == "5.0 GB"


def test_badges_meta_and_assets():
    asset = github_releases.Asset(
        "a.whl", "https://x/a.whl", size=2048, download_count=1200
    )
    rels = [
        make_release(
            tag_name="v2.0.0",
            description="## Breaking changes\n- gone",
            author="octo",
            author_url="https://github.com/octo",
            assets=[asset, github_releases.Asset("b", "https://x/b")],
        ),
        make_release(
            tag_name="v2.1.0b1",
            is_prerelease=True,
            published_at=datetime.date(2001, 1, 1),
        ),
        make_release(tag_name="v1.0.0", published_at=datetime.date(1999, 1, 1)),
    ]
    rels.sort(key=lambda r: r.published_at, reverse=True)
    out = render.render_changelog(
        rels,
        options=render.Options(
            badges=True, author=True, compare=True, assets=True, breaking_summary=True
        ),
    )
    assert out.startswith(
        '<details class="danger" markdown="1">\n<summary>Breaking changes in 2.0.0</summary>'
    )
    assert "releasekit-badge-prerelease" in out
    assert out.count("releasekit-badge-latest") == 1
    assert "by [@octo](https://github.com/octo)" in out
    assert "[Compare](https://example.com/compare/v2.1.0b1...v2.0.0)" not in out
    assert (
        "**Assets:** [a.whl](https://x/a.whl) (2.0 KB, 1,200 downloads), [b](https://x/b)"
        in out
    )
    # The oldest release has nothing to compare with.
    assert out.count("[Compare]") == 2


def test_author_without_url_and_no_features_by_default():
    release = make_release(author="octo")
    assert "by @octo" in render.render_release(
        release, options=render.Options(author=True)
    )
    assert "octo" not in render.render_release(release)


@pytest.mark.parametrize(
    ("tag", "group_by", "expected"),
    [
        ("v2.4.1", "minor", ("2.4", "2.4.x")),
        ("v2.4.1", "major", ("2", "2.x")),
        ("3", "minor", ("3.0", "3.0.x")),
        ("pkg-v1.2.0rc1", "minor", ("1.2", "1.2.x")),
        ("nightly", "major", ("other", "Other releases")),
    ],
)
def test_group_of(tag, group_by, expected):
    assert render.group_of(tag, group_by) == expected


def test_grouping_and_collapsing():
    rels = [
        make_release(tag_name="v2.1.0", published_at=datetime.date(2002, 1, 1)),
        make_release(tag_name="v2.0.1", published_at=datetime.date(2001, 6, 1)),
        make_release(tag_name="v2.0.0", published_at=datetime.date(2001, 1, 1)),
    ]
    plain = render.render_changelog(rels, options=render.Options(group_by="minor"))
    assert "## 2.1.x" in plain
    assert "### 2.1.0: A new hope" in plain
    assert "<details" not in plain

    out = render.render_changelog(
        rels, options=render.Options(group_by="minor", collapse_older=1)
    )
    assert '<details class="releasekit-group" open markdown="1">' in out
    assert '<details class="releasekit-group" markdown="1">' in out
    assert "<summary>2 releases</summary>" in out
    assert "<summary>1 release</summary>" in out


def test_template(tmp_path):
    path = tmp_path / "t.md"
    path.write_text(
        "{{ r.heading }} {{ r.version }}{{ ' (latest)' if r.is_latest }}\n"
        "{% for a in r.assets %}{{ a.size | human_size }}\n{% endfor %}"
        "{{ r.body }}\n"
    )
    template = render.load_template(str(path))
    out = render.render_changelog(
        [make_release(assets=[github_releases.Asset("a", "u", size=2048)])],
        options=render.Options(template=template),
    )
    assert out == "## 1.0.0 (latest)\n2.0 KB\nyay\n"


def test_template_errors(tmp_path):
    with pytest.raises(exceptions.ChangelogError):
        render.load_template(str(tmp_path / "missing.md"))
    bad = tmp_path / "bad.md"
    bad.write_text("{{ r.nope }}")
    with pytest.raises(exceptions.ChangelogError, match=r"v1\.0\.0"):
        render.render_release(
            make_release(),
            options=render.Options(template=render.load_template(str(bad))),
        )


def test_convert_alerts():
    notes = (
        "Intro\n> [!NOTE]\n> first\n>\n> second\n\n"
        "> [!CAUTION]\n> careful\n\n"
        "> plain quote\n\n"
        "```\n> [!TIP]\n> kept\n```\n"
    )
    assert render.convert_alerts(notes) == (
        "Intro\n\n"
        '!!! note "Note"\n    first\n\n    second\n\n\n'
        '!!! danger "Caution"\n    careful\n\n\n'
        "> plain quote\n\n"
        "```\n> [!TIP]\n> kept\n```"
    )


def test_local_rendering_converts_alerts():
    out = render.render_release(make_release(description="> [!TIP]\n> hi"))
    assert '!!! tip "Tip"\n    hi' in out


@pytest.mark.parametrize(
    "heading",
    ["## Non-breaking changes", "## No breaking changes", "## Nothing breaking here"],
)
def test_not_breaking_headings_are_ignored(heading):
    assert render.extract_breaking(f"{heading}\n- a thing\n") == []


def test_extract_breaking_ignores_tables_and_stops_at_rules():
    notes = (
        "## Breaking changes\n- one\n\n"
        "| a | b |\n| --- | --- |\n| 1 | 2 |\n\n"
        "- two\n\n---\nFooter text\n"
    )
    assert render.extract_breaking(notes) == ["one", "two"]


def test_breaking_summary_is_capped():
    items = "\n".join(f"- item {i}" for i in range(8))
    out = render.render_changelog(
        [make_release(description=f"## Breaking changes\n{items}")],
        options=render.Options(breaking_summary=True),
    )
    summary = out.split("<a id=")[0]
    assert "item 4" in summary
    assert "item 5" not in summary
    assert "*and 3 more in the [release notes](#release-1-0-0)*" in summary


def test_breaking_summary_short_lists_are_not_capped():
    out = render.render_changelog(
        [make_release(description="## Breaking changes\n- a\n- b\n- c")],
        options=render.Options(breaking_summary=True),
    )
    assert "more in" not in out


def test_breaking_summary_only_covers_the_current_release():
    old = make_release(
        tag_name="v1.0.0",
        description="## Breaking changes\n- old one",
        published_at=datetime.date(1999, 1, 1),
    )
    new = make_release(tag_name="v2.0.0", description="## Features\n- shiny")
    out = render.render_changelog(
        [new, old], options=render.Options(breaking_summary=True)
    )
    assert "<summary>" not in out  # The current release has no breaking changes.
    assert "old one" in out  # Still in the notes of that release.

    new.description = "## Breaking changes\n- new one"
    out = render.render_changelog(
        [new, old], options=render.Options(breaking_summary=True)
    )
    summary = out.split("<a id=")[0]
    assert "Breaking changes in 2.0.0" in summary
    assert "new one" in summary
    assert "old one" not in summary


def test_collapse_notes_keeps_only_the_latest_open():
    rels = [
        make_release(
            tag_name="v2.0.0b1",
            is_prerelease=True,
            published_at=datetime.date(2003, 1, 1),
        ),
        make_release(tag_name="v1.1.0", published_at=datetime.date(2002, 1, 1)),
        make_release(tag_name="v1.0.0", published_at=datetime.date(2001, 1, 1)),
    ]
    out = render.render_changelog(rels, options=render.Options(collapse_notes=True))
    assert out.count('<details class="releasekit-notes" open markdown="1">') == 1
    assert out.count('<details class="releasekit-notes" markdown="1">') == 2
    # The latest release is 1.1.0, not the newer pre-release.
    latest = out.split("## 1.1.0")[1].split("## 1.0.0")[0]
    assert 'releasekit-notes" open' in latest
    # Headings and the summary line stay outside of the fold.
    assert out.index("## 2.0.0b1") < out.index("<details")


def test_collapse_notes_without_notes_adds_no_fold():
    out = render.render_release(
        make_release(description=None), options=render.Options(collapse_notes=True)
    )
    assert "<details" not in out


def test_collapse_notes_labels_assets_only_releases():
    out = render.render_release(
        make_release(description=None, assets=[github_releases.Asset("a", "u")]),
        options=render.Options(collapse_notes=True, assets=True),
    )
    assert "<summary>Assets</summary>" in out


def test_group_of_the_latest_release_is_never_folded():
    rels = [
        make_release(
            tag_name="v3.0.0b1",
            is_prerelease=True,
            published_at=datetime.date(2003, 1, 1),
        ),
        make_release(tag_name="v2.0.0", published_at=datetime.date(2002, 1, 1)),
        make_release(tag_name="v1.0.0", published_at=datetime.date(2001, 1, 1)),
    ]
    out = render.render_changelog(
        rels, options=render.Options(group_by="major", collapse_older=1)
    )
    # 3.x is open as the newest group, 2.x because it holds the latest release.
    assert out.count('<details class="releasekit-group" open markdown="1">') == 2
    assert out.count('<details class="releasekit-group" markdown="1">') == 1


# Selecting releases


def series():
    """Newest first: 3.0.0b1 (pre-release), 2.1.0, 2.0.0, pkg-1.0.0, 1.0.0."""
    return [
        make_release(
            tag_name="v3.0.0b1",
            is_prerelease=True,
            published_at=datetime.date(2005, 1, 1),
        ),
        make_release(tag_name="v2.1.0", published_at=datetime.date(2004, 1, 1)),
        make_release(tag_name="v2.0.0", published_at=datetime.date(2003, 1, 1)),
        make_release(tag_name="pkg-1.0.0", published_at=datetime.date(2002, 1, 1)),
        make_release(tag_name="v1.0.0", published_at=datetime.date(2001, 1, 1)),
    ]


def tags(releases):
    return [r.tag_name for r in releases]


def test_select_releases_limit():
    options = render.Options(limit=2)
    assert tags(render.select_releases(series(), True, options)) == [
        "v3.0.0b1",
        "v2.1.0",
    ]
    assert tags(render.select_releases(series(), False, options)) == [
        "v2.1.0",
        "v2.0.0",
    ]


def test_select_releases_by_tag_and_date():
    def pick(**kw):
        return tags(render.select_releases(series(), True, render.Options(**kw)))

    assert pick(since="v2.0.0") == ["v3.0.0b1", "v2.1.0", "v2.0.0"]
    assert pick(since="2.0.0") == ["v3.0.0b1", "v2.1.0", "v2.0.0"]  # v is optional
    assert pick(until="v2.0.0") == ["v2.0.0", "pkg-1.0.0", "v1.0.0"]
    assert pick(since="v2.0.0", until="v2.1.0") == ["v2.1.0", "v2.0.0"]
    assert pick(since="v2.1.0", until="v2.0.0") == []  # an empty range
    assert pick(since="2003-01-01") == ["v3.0.0b1", "v2.1.0", "v2.0.0"]
    assert pick(until="2002-01-01") == ["pkg-1.0.0", "v1.0.0"]
    assert pick(since="2003-01-01", until="2004-06-01", limit=1) == ["v2.1.0"]


def test_select_releases_unknown_bound():
    for name in ("since", "until"):
        with pytest.raises(exceptions.ChangelogError, match=name):
            render.select_releases(series(), True, render.Options(**{name: "v9.9.9"}))


def test_select_releases_bounds_must_survive_other_filters():
    # The pre-release is filtered out first, so it cannot be a bound.
    with pytest.raises(exceptions.ChangelogError):
        render.select_releases(series(), False, render.Options(since="v3.0.0b1"))


def test_select_releases_by_tag_patterns():
    def pick(**kw):
        options = render.Options(
            **{k: render.compile_patterns(v, k) for k, v in kw.items()}
        )
        return tags(render.select_releases(series(), True, options))

    assert pick(include_tags=[r"^pkg-"]) == ["pkg-1.0.0"]
    assert pick(exclude_tags=[r"^pkg-", "b1$"]) == ["v2.1.0", "v2.0.0", "v1.0.0"]
    assert pick(include_tags=[r"^v2"], exclude_tags=[r"2\.1"]) == ["v2.0.0"]


def test_invalid_pattern():
    with pytest.raises(exceptions.ChangelogError, match=r"include_tags"):
        render.compile_patterns(["("], "include_tags")


def test_compare_link_uses_releases_that_are_not_shown():
    out = render.render_changelog(
        series(), options=render.Options(limit=1, compare=True)
    )
    assert "compare/v2.1.0...v3.0.0b1" in out
    out = render.render_changelog(
        series(),
        options=render.Options(
            compare=True, exclude_tags=render.compile_patterns(["^pkg-"], "x"), limit=3
        ),
    )
    # Excluded tags are skipped, but a release cut off by the limit is not.
    assert "compare/v2.0.0...v2.1.0" in out
    assert "compare/v1.0.0...v2.0.0" in out


def test_no_release_matches_the_filters():
    out = render.render_changelog(
        series(), options=render.Options(limit=1, until="2000-01-01")
    )
    assert out == "*No releases match the configured filters.*\n"
    out = render.render_changelog([make_release(is_draft=True)])
    assert "No releases have been published" in out


def test_latest_is_taken_from_the_shown_releases():
    out = render.render_changelog(
        series(), options=render.Options(badges=True, until="v2.0.0", limit=2)
    )
    assert out.count("releasekit-badge-latest") == 1


# Breaking keywords


def test_breaking_keywords_in_headings_and_list_items():
    keywords = render.compile_patterns(
        [r"removed?\b", r"deprecat"], "breaking_keywords"
    )
    notes = (
        "## Removed features\n- gone one\n- gone two\n\n"
        "## Fixes\n- Deprecated the old API\n- Fixed a typo\n"
    )
    assert render.extract_breaking(notes) == []
    assert render.extract_breaking(notes, keywords) == [
        "gone one",
        "gone two",
        "Deprecated the old API",
    ]


def test_breaking_keywords_reach_badges_and_summary():
    options = render.Options(
        badges=True,
        breaking_summary=True,
        breaking_keywords=render.compile_patterns(["label: breaking-change"], "x"),
    )
    release = make_release(description="- Rework the CLI (label: breaking-change)")
    out = render.render_release(release, options=options)
    assert "releasekit-badge-breaking" in out
    assert "releasekit-badge-breaking" not in render.render_release(
        release, options=render.Options(badges=True)
    )
    summary = render.render_changelog([release], options=options).split("<a id=")[0]
    assert "Rework the CLI" in summary


def test_extract_breaking_skips_code_in_a_section():
    notes = "## Breaking changes\n- a\n```\n- not an item\n```\n- b\n"
    assert render.extract_breaking(notes) == ["a", "b"]
    # A paragraph per line, until the first list item.
    assert render.extract_breaking("## Breaking\nOne.\nTwo.\n") == ["One.", "Two."]
