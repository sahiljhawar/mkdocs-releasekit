"""Render GitHub releases as Markdown for inclusion in a MkDocs page."""

from __future__ import annotations

import re

from . import exceptions, github_releases

_FENCE_RE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
_ATX_HEADING_RE = re.compile(r"^(\s{0,3})(#{1,6})(?=\s|$)")
_SETEXT_RE = re.compile(r"^\s{0,3}(=+|-+)\s*$")


def extract_pypi_package_name(url: str | None) -> str | None:
    if not url:
        return None
    stripped_url = url.rstrip("/")
    prefix = "https://pypi.org/project/"
    if not stripped_url.startswith(prefix):
        raise exceptions.ChangelogError(
            "Changelog needs a PyPI project URL "
            f"(https://pypi.org/project/:project). Received {url}"
        )
    return stripped_url[len(prefix) :]


def get_release_title(title: str | None, tag: str) -> str:
    version = tag.removeprefix("v")
    if not title:
        return version
    return title if version in title else f"{version}: {title}"


def make_id(version: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", f"release-{version}".lower()).strip("-")
    return slug


def demote_headings(markdown: str, minimum_level: int) -> str:
    """Make sure no heading in ``markdown`` is shallower than ``minimum_level``.

    Headings inside fenced code blocks are left alone. Setext headings are
    converted to ATX headings first.
    """
    lines = markdown.splitlines()

    # Convert setext headings ("Title\n=====") to ATX, outside fences.
    converted: list[str] = []
    fence: str | None = None
    i = 0
    while i < len(lines):
        line = lines[i]
        m = _FENCE_RE.match(line)
        if m:
            marker = m.group(1)
            if fence is None:
                fence = marker[0]
            elif marker[0] == fence:
                fence = None
        if (
            fence is None
            and i + 1 < len(lines)
            and line.strip()
            and not line.lstrip().startswith(("#", ">", "-", "*", "+", "|"))
            and (sm := _SETEXT_RE.match(lines[i + 1]))
        ):
            level = 1 if sm.group(1).startswith("=") else 2
            converted.append(f"{'#' * level} {line.strip()}")
            i += 2
            continue
        converted.append(line)
        i += 1

    headings = []
    fence = None
    for idx, line in enumerate(converted):
        m = _FENCE_RE.match(line)
        if m:
            marker = m.group(1)
            if fence is None:
                fence = marker[0]
            elif marker[0] == fence:
                fence = None
            continue
        if fence is None and (hm := _ATX_HEADING_RE.match(line)):
            headings.append((idx, len(hm.group(2))))

    if not headings:
        return "\n".join(converted)

    shallowest = min(level for _, level in headings)
    shift = max(0, minimum_level - shallowest)
    if shift == 0:
        return "\n".join(converted)

    for idx, level in headings:
        new_level = min(6, level + shift)
        converted[idx] = _ATX_HEADING_RE.sub(
            lambda m, n=new_level: f"{m.group(1)}{'#' * n}", converted[idx], count=1
        )
    return "\n".join(converted)


SPLIT_TOKEN = "GHCHANGELOGSPLITMARKER"
_SPLIT_RE = re.compile(rf"<p[^>]*>\s*{SPLIT_TOKEN}(\d+)\s*</p>")
_HEADING_HTML_RE = re.compile(r"<h([1-6])([^>]*)>(.*?)</h\1>", re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")


def prepare_body(release: github_releases.Release, heading_level: int) -> str:
    return demote_headings((release.description or "").strip(), heading_level + 1)


def join_bodies(bodies: list[str]) -> str:
    """Join release bodies into one document for a single rendering call."""
    return "\n\n".join(f"{body}\n\n{SPLIT_TOKEN}{i}\n" for i, body in enumerate(bodies))


def split_html(html: str, count: int) -> list[str]:
    """Inverse of ``join_bodies`` on the rendered HTML."""
    pieces = _SPLIT_RE.split(html)
    # re.split with one capture group: [html0, "0", html1, "1", ..., htmlN]
    if len(pieces) != 2 * count + 1 or pieces[1::2] != [str(i) for i in range(count)]:
        raise exceptions.ChangelogError(
            "Could not split the HTML rendered by GitHub back into releases"
        )
    return [piece.strip() for piece in pieces[0:-1:2]]


def clean_html(html: str, anchor_prefix: str) -> str:
    """Make GitHub-rendered HTML safe to embed in a Markdown document.

    Gives headings stable ids (they are not seen by the toc extension) and
    removes custom elements that Python-Markdown would wrap in paragraphs.
    """
    html = re.sub(r"</?markdown-accessiblity-table>", "", html)
    seen: dict[str, int] = {}

    def add_id(m: re.Match[str]) -> str:
        level, attrs, inner = m.groups()
        text = _TAG_RE.sub("", inner)
        slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "section"
        n = seen.get(slug, 0)
        seen[slug] = n + 1
        slug = slug if n == 0 else f"{slug}-{n}"
        return f'<h{level}{attrs} id="{anchor_prefix}-{slug}">{inner}</h{level}>'

    html = _HEADING_HTML_RE.sub(add_id, html)
    # Blank lines would end the raw HTML block, except inside <pre>.
    parts = re.split(r"(<pre\b.*?</pre>)", html, flags=re.DOTALL)
    return "".join(
        part if i % 2 else re.sub(r"\n\s*\n+", "\n", part)
        for i, part in enumerate(parts)
    )


def render_release(
    release: github_releases.Release,
    pypi_name: str | None = None,
    heading_level: int = 2,
    body_html: str | None = None,
) -> str | None:
    if release.is_draft:
        return None

    tag = release.tag_name
    version = tag.removeprefix("v")
    title = get_release_title(title=release.name, tag=tag)
    date = release.published_at.isoformat()

    links = [f"[GitHub]({release.url})"]
    if pypi_name:
        links.append(f"[PyPI](https://pypi.org/project/{pypi_name}/{version}/)")

    parts = [
        f'<a id="{make_id(version)}"></a>',
        "",
        f"{'#' * heading_level} {title}",
        "",
        f"*Released on {date} - {' - '.join(links)}*",
    ]
    if body_html is not None:
        if body_html.strip():
            parts += ["", body_html.strip()]
    elif body := (release.description or "").strip():
        parts += ["", demote_headings(body, heading_level + 1)]
    return "\n".join(parts)


def render_changelog(
    releases: list[github_releases.Release] | tuple[github_releases.Release, ...],
    pypi_name: str | None = None,
    include_prereleases: bool = True,
    heading_level: int = 2,
    bodies_html: dict[str, str] | None = None,
) -> str:
    chunks = []
    for release in releases:
        if release.is_prerelease and not include_prereleases:
            continue
        chunk = render_release(
            release,
            pypi_name=pypi_name,
            heading_level=heading_level,
            body_html=(bodies_html or {}).get(release.tag_name),
        )
        if chunk is not None:
            chunks.append(chunk)
    if not chunks:
        return "*No releases have been published yet.*\n"
    return "\n\n".join(chunks) + "\n"


def no_token_notice(changelog_url: str | None) -> str:
    text = (
        '!!! warning ""\n'
        "    Changelog was not built because unauthenticated GitHub API access "
        "failed and no GitHub authentication token was found. An access token "
        "can be provided using the `MKDOCS_RELEASEKIT_TOKEN` (or "
        "`GITHUB_TOKEN`) environment variable or the `token` option of the "
        "`releasekit` plugin in `mkdocs.yml`, or it can be automatically "
        "located from a configured git credential helper."
    )
    if changelog_url:
        text += (
            f'\n\n!!! tip ""\n    Find the project changelog [here]({changelog_url}).'
        )
    return text + "\n"
