"""Render GitHub releases as Markdown for inclusion in a MkDocs page."""

from __future__ import annotations

import dataclasses
import datetime
import re
import urllib.parse
from collections.abc import Sequence

import jinja2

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


@dataclasses.dataclass(frozen=True)
class Options:
    """Optional layout features. Everything is off by default."""

    badges: bool = False
    author: bool = False
    compare: bool = False
    assets: bool = False
    breaking_summary: bool = False
    group_by: str = "none"
    # Number of newest groups left open. None means groups are not collapsible.
    collapse_older: int | None = None
    # Fold the notes of every release except the latest.
    collapse_notes: bool = False
    template: jinja2.Template | None = None
    # Which releases to show. See ``select_releases``.
    limit: int | None = None
    since: str | None = None
    until: str | None = None
    include_tags: tuple[re.Pattern[str], ...] = ()
    exclude_tags: tuple[re.Pattern[str], ...] = ()
    # Extra regular expressions that mark headings and list items as breaking.
    breaking_keywords: tuple[re.Pattern[str], ...] = ()

    @property
    def grouped(self) -> bool:
        return self.group_by != "none"


@dataclasses.dataclass
class ReleaseView:
    """What a release template gets to work with (``r`` in the template)."""

    tag: str
    version: str
    title: str
    date: datetime.date
    url: str
    anchor: str
    heading: str
    heading_level: int
    is_prerelease: bool
    is_latest: bool
    author: str | None
    author_url: str | None
    compare_url: str | None
    pypi_url: str | None
    assets: list[github_releases.Asset]
    breaking: list[str]
    body: str
    body_is_html: bool


_ALERT_RE = re.compile(
    r"^ {0,3}>\s*\[!(?P<kind>NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\s*$", re.IGNORECASE
)
_QUOTE_LINE_RE = re.compile(r"^ {0,3}>\s?(?P<text>.*)$")
# Material for MkDocs has no "important" admonition, "info" is the closest.
_ALERT_ADMONITIONS = {
    "note": "note",
    "tip": "tip",
    "important": "info",
    "warning": "warning",
    "caution": "danger",
}


def convert_alerts(markdown: str) -> str:
    """Turn GitHub alerts (``> [!NOTE]``) into admonitions, for local rendering."""
    out: list[str] = []
    lines = markdown.splitlines()
    fence: str | None = None
    i = 0
    while i < len(lines):
        line = lines[i]
        if fm := _FENCE_RE.match(line):
            marker = fm.group(1)[0]
            fence = marker if fence is None else None if fence == marker else fence
        elif fence is None and (am := _ALERT_RE.match(line)):
            kind = am.group("kind").lower()
            i += 1
            body = []
            while i < len(lines) and (qm := _QUOTE_LINE_RE.match(lines[i])):
                body.append(qm.group("text"))
                i += 1
            if out and out[-1].strip():
                out.append("")
            out.append(f'!!! {_ALERT_ADMONITIONS[kind]} "{kind.capitalize()}"')
            out += [f"    {text}" if text.strip() else "" for text in body]
            out.append("")
            continue
        out.append(line)
        i += 1
    return "\n".join(out)


def compile_patterns(patterns: Sequence[str], what: str) -> tuple[re.Pattern[str], ...]:
    """Compile user supplied regular expressions, case insensitively."""
    compiled = []
    for pattern in patterns:
        try:
            compiled.append(re.compile(pattern, re.IGNORECASE))
        except re.error as exc:
            raise exceptions.ChangelogError(
                f"Invalid regular expression {pattern!r} in {what}: {exc}"
            ) from exc
    return tuple(compiled)


def release_series(
    releases: Sequence[github_releases.Release],
    include_prereleases: bool = True,
    options: Options | None = None,
) -> list[github_releases.Release]:
    """The releases that make up the changelog, before ``limit``, ``since``
    and ``until`` trim it. Drafts are always left out."""
    options = options or Options()
    series = [
        r
        for r in releases
        if not r.is_draft and (include_prereleases or not r.is_prerelease)
    ]
    if options.include_tags:
        series = [
            r for r in series if any(p.search(r.tag_name) for p in options.include_tags)
        ]
    if options.exclude_tags:
        series = [
            r
            for r in series
            if not any(p.search(r.tag_name) for p in options.exclude_tags)
        ]
    return series


_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _bound_index(series: list[github_releases.Release], spec: str, option: str) -> int:
    wanted = spec.strip().removeprefix("v")
    for i, release in enumerate(series):
        if (
            release.tag_name == spec.strip()
            or release.tag_name.removeprefix("v") == wanted
        ):
            return i
    raise exceptions.ChangelogError(
        f"The {option} option is {spec!r}, which is neither a date (YYYY-MM-DD) nor "
        "the tag of a release that is part of this changelog."
    )


def select_releases(
    releases: Sequence[github_releases.Release],
    include_prereleases: bool = True,
    options: Options | None = None,
) -> list[github_releases.Release]:
    """The releases to show, newest first.

    ``since`` is the oldest release to include and ``until`` the newest one,
    each given as a tag or as a date. ``limit`` then keeps the newest ones.
    """
    options = options or Options()
    series = release_series(releases, include_prereleases, options)
    # Both bounds are looked up in the whole series, so one cannot hide the other.
    start, stop = 0, len(series)
    if options.since and not _DATE_RE.fullmatch(options.since):
        stop = _bound_index(series, options.since, "since") + 1
    if options.until and not _DATE_RE.fullmatch(options.until):
        start = _bound_index(series, options.until, "until")
    shown = series[start:stop]
    if options.since and _DATE_RE.fullmatch(options.since):
        day = datetime.date.fromisoformat(options.since)
        shown = [r for r in shown if r.published_at >= day]
    if options.until and _DATE_RE.fullmatch(options.until):
        day = datetime.date.fromisoformat(options.until)
        shown = [r for r in shown if r.published_at <= day]
    if options.limit is not None:
        shown = shown[: options.limit]
    return shown


def release_heading_level(heading_level: int, options: Options) -> int:
    """Heading level of a single release: one deeper when releases are grouped."""
    return heading_level + 1 if options.grouped else heading_level


def human_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    raise NotImplementedError("Unreachable")


def compare_url(release_url: str, previous_tag: str, tag: str) -> str:
    """GitHub compare URL between two tags, derived from a release URL."""
    base = release_url.split("/releases/", 1)[0]
    quote = lambda t: urllib.parse.quote(t, safe="/")  # noqa: E731
    return f"{base}/compare/{quote(previous_tag)}...{quote(tag)}"


_BULLET_RE = re.compile(r"^(?P<indent>\s*)(?:[-*+]|\d+[.)])\s+(?P<text>.*)$")
_BREAKING_BULLET_RE = re.compile(
    r"^(?:\*\*|__)?\s*(?:breaking\b|\w+(?:\([^)]*\))?!:)", re.IGNORECASE
)


# Headings such as "Non-breaking changes" or "No breaking changes".
_NOT_BREAKING_RE = re.compile(
    r"\b(?:non|no|not|without|nothing)[\s-]+(?:\w+\s+)?breaking", re.IGNORECASE
)


def _is_breaking_heading(line: str) -> bool:
    text = line.lower()
    return "breaking" in text and not _NOT_BREAKING_RE.search(text)


def extract_breaking(
    markdown: str | None, keywords: Sequence[re.Pattern[str]] = ()
) -> list[str]:
    """Breaking changes announced in release notes, as Markdown snippets.

    Two conventions are recognised: a heading containing "breaking" (every list
    item below it, or its text when it has no list), and list items that start
    with "BREAKING" or use a conventional commit ``type!:`` prefix. ``keywords``
    are extra patterns that count when found anywhere in a heading or list item.
    """
    if not markdown:
        return []
    found: list[str] = []
    section_level: int | None = None
    section: list[str] = []
    fence: str | None = None

    def flush() -> None:
        if section:
            found.extend(_section_items(section))
            section.clear()

    for line in markdown.splitlines():
        if fm := _FENCE_RE.match(line):
            marker = fm.group(1)[0]
            fence = marker if fence is None else None if fence == marker else fence
            if section_level is not None:
                section.append(line)
            continue
        if fence is None and (hm := _ATX_HEADING_RE.match(line)):
            level = len(hm.group(2))
            if section_level is not None and level <= section_level:
                flush()
                section_level = None
            title = line.strip().lstrip("#").strip()
            if section_level is None and (
                _is_breaking_heading(line) or any(k.search(title) for k in keywords)
            ):
                section_level = level
            continue
        if section_level is not None:
            section.append(line)
        elif fence is None and (bm := _BULLET_RE.match(line)):
            text = bm.group("text").strip()
            if _BREAKING_BULLET_RE.match(text) or any(k.search(text) for k in keywords):
                found.append(text)
    flush()
    seen: set[str] = set()
    return [x for x in found if not (x in seen or seen.add(x))]


_RULE_RE = re.compile(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$")


def _section_items(lines: list[str]) -> list[str]:
    items: list[list[str]] = []
    base: int | None = None
    fence: str | None = None
    for line in lines:
        if fm := _FENCE_RE.match(line):
            marker = fm.group(1)[0]
            fence = marker if fence is None else None if fence == marker else fence
            continue
        if fence is not None:
            continue  # Code is no list item either.
        if _RULE_RE.match(line):
            break  # A horizontal rule ends the section.
        if not line.strip() or line.lstrip().startswith("|"):
            continue  # Blank lines, and table rows, which are no list items.
        bm = _BULLET_RE.match(line)
        indent = len(line) - len(line.lstrip())
        if bm and (base is None or indent <= base):
            base = indent
            items.append([bm.group("text").strip()])
        elif base is not None:
            items[-1].append(line.strip())
        else:
            items.append([line.strip()])
    return [" ".join(item) for item in items]


# A summary should stay short: further items are left to the release itself.
SUMMARY_ITEMS_PER_RELEASE = 5


def breaking_summary(views: Sequence[ReleaseView]) -> str:
    """A collapsed block listing the breaking changes of the given releases."""
    views = [v for v in views if v.breaking]
    chunks = []
    for view in views:
        lines = [f"**[{view.version}](#{view.anchor})**", ""]
        lines += [f"- {item}" for item in view.breaking[:SUMMARY_ITEMS_PER_RELEASE]]
        if (more := len(view.breaking) - SUMMARY_ITEMS_PER_RELEASE) > 0:
            lines.append(f"- *and {more} more in the [release notes](#{view.anchor})*")
        chunks.append("\n".join(lines))
    if not chunks:
        return ""
    label = views[0].version if len(chunks) == 1 else f"{len(chunks)} releases"
    # Material for MkDocs styles <details class="danger"> like a collapsible
    # admonition. Other themes show a plain disclosure widget.
    return (
        '<details class="danger" markdown="1">\n'
        f"<summary>Breaking changes in {label}</summary>\n\n"
        + "\n\n".join(chunks)
        + "\n\n</details>\n"
    )


def _badge(kind: str, label: str) -> str:
    return f'<span class="releasekit-badge releasekit-badge-{kind}">{label}</span>'


def build_view(
    release: github_releases.Release,
    pypi_name: str | None = None,
    heading_level: int = 2,
    body_html: str | None = None,
    previous: github_releases.Release | None = None,
    is_latest: bool = False,
    breaking_keywords: Sequence[re.Pattern[str]] = (),
) -> ReleaseView:
    tag = release.tag_name
    version = tag.removeprefix("v")
    if body_html is not None:
        body, body_is_html = body_html.strip(), True
    else:
        body = convert_alerts(
            demote_headings((release.description or "").strip(), heading_level + 1)
        )
        body_is_html = False
    return ReleaseView(
        tag=tag,
        version=version,
        title=get_release_title(title=release.name, tag=tag),
        date=release.published_at,
        url=release.url,
        anchor=make_id(version),
        heading="#" * heading_level,
        heading_level=heading_level,
        is_prerelease=release.is_prerelease,
        is_latest=is_latest,
        author=release.author,
        author_url=release.author_url,
        compare_url=(
            compare_url(release.url, previous.tag_name, tag) if previous else None
        ),
        pypi_url=(
            f"https://pypi.org/project/{pypi_name}/{version}/" if pypi_name else None
        ),
        assets=list(release.assets),
        breaking=extract_breaking(release.description, breaking_keywords),
        body=body,
        body_is_html=body_is_html,
    )


def _asset_line(assets: list[github_releases.Asset]) -> str:
    items = []
    for asset in assets:
        details = [human_size(asset.size)] if asset.size else []
        if asset.download_count:
            details.append(f"{asset.download_count:,} downloads")
        suffix = f" ({', '.join(details)})" if details else ""
        items.append(f"[{asset.name}]({asset.url}){suffix}")
    return "**Assets:** " + ", ".join(items)


def _default_layout(view: ReleaseView, options: Options) -> str:
    links = [f"[GitHub]({view.url})"]
    if view.pypi_url:
        links.append(f"[PyPI]({view.pypi_url})")
    if options.compare and view.compare_url:
        links.append(f"[Compare]({view.compare_url})")

    released = f"Released on {view.date.isoformat()}"
    if options.author and view.author:
        who = f"@{view.author}"
        released += (
            f" by [{who}]({view.author_url})" if view.author_url else f" by {who}"
        )
    meta = f"*{released} - {' - '.join(links)}*"

    if options.badges:
        badges = []
        if view.is_latest:
            badges.append(_badge("latest", "Latest"))
        if view.is_prerelease:
            badges.append(_badge("prerelease", "Pre-release"))
        if view.breaking:
            badges.append(_badge("breaking", "Breaking changes"))
        if badges:
            meta = f"{' '.join(badges)} {meta}"

    parts = [
        f'<a id="{view.anchor}"></a>',
        "",
        f"{view.heading} {view.title}",
        "",
        meta,
    ]
    details = []
    if options.assets and view.assets:
        details.append(_asset_line(view.assets))
    if view.body:
        details.append(view.body)
    if options.collapse_notes and details:
        # Heading and summary line stay visible, the rest folds away.
        is_open = " open" if view.is_latest else ""
        label = "Release notes" if view.body else "Assets"
        parts += [
            "",
            f'<details class="releasekit-notes"{is_open} markdown="1">',
            f"<summary>{label}</summary>",
            "",
            "\n\n".join(details),
            "",
            "</details>",
        ]
    else:
        for item in details:
            parts += ["", item]
    return "\n".join(parts)


def _jinja_environment() -> jinja2.Environment:
    env = jinja2.Environment(
        autoescape=False,
        undefined=jinja2.StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=False,
    )
    env.filters["human_size"] = human_size
    return env


def load_template(path: str) -> jinja2.Template:
    try:
        with open(path, encoding="utf-8") as f:
            return _jinja_environment().from_string(f.read())
    except (OSError, jinja2.TemplateError) as exc:
        raise exceptions.ChangelogError(
            f"Could not load the release template {path}: {exc}"
        ) from exc


def _apply_template(template: jinja2.Template, view: ReleaseView) -> str:
    try:
        return template.render(r=view, release=view).strip("\n")
    except jinja2.TemplateError as exc:
        raise exceptions.ChangelogError(
            f"Error in the release template for {view.tag}: {exc}"
        ) from exc


def render_release(
    release: github_releases.Release,
    pypi_name: str | None = None,
    heading_level: int = 2,
    body_html: str | None = None,
    *,
    options: Options | None = None,
    previous: github_releases.Release | None = None,
    is_latest: bool = False,
) -> str | None:
    if release.is_draft:
        return None
    view = build_view(
        release,
        pypi_name=pypi_name,
        heading_level=heading_level,
        body_html=body_html,
        previous=previous,
        is_latest=is_latest,
        breaking_keywords=(options.breaking_keywords if options else ()),
    )
    return render_view(view, options or Options())


def render_view(view: ReleaseView, options: Options) -> str:
    if options.template is not None:
        return _apply_template(options.template, view)
    return _default_layout(view, options)


_VERSION_RE = re.compile(r"(\d+)(?:\.(\d+))?")


def group_of(tag: str, group_by: str) -> tuple[str, str]:
    """Sort key and label of the group a release tag belongs to."""
    m = _VERSION_RE.search(tag)
    if not m:
        return "other", "Other releases"
    major, minor = m.group(1), m.group(2) or "0"
    if group_by == "major":
        return major, f"{major}.x"
    return f"{major}.{minor}", f"{major}.{minor}.x"


def _render_groups(
    chunks: list[tuple[github_releases.Release, str]],
    heading_level: int,
    options: Options,
    latest: github_releases.Release | None = None,
) -> str:
    groups: dict[str, tuple[str, list[str]]] = {}
    latest_group = None
    for release, chunk in chunks:
        key, label = group_of(release.tag_name, options.group_by)
        groups.setdefault(key, (label, []))[1].append(chunk)
        if release is latest:
            latest_group = key

    out = []
    for index, (key, (label, members)) in enumerate(groups.items()):
        anchor = make_id(f"group-{label}").replace("release-", "releases-", 1)
        parts = [f'<a id="{anchor}"></a>', "", f"{'#' * heading_level} {label}", ""]
        body = "\n\n".join(members)
        if options.collapse_older is None:
            parts.append(body)
        else:
            count = len(members)
            noun = "release" if count == 1 else "releases"
            # The group of the latest release is never folded.
            is_open = (
                " open" if index < options.collapse_older or key == latest_group else ""
            )
            parts += [
                f'<details class="releasekit-group"{is_open} markdown="1">',
                f"<summary>{count} {noun}</summary>",
                "",
                body,
                "",
                "</details>",
            ]
        out.append("\n".join(parts))
    return "\n\n".join(out)


def render_changelog(
    releases: list[github_releases.Release] | tuple[github_releases.Release, ...],
    pypi_name: str | None = None,
    include_prereleases: bool = True,
    heading_level: int = 2,
    bodies_html: dict[str, str] | None = None,
    *,
    options: Options | None = None,
) -> str:
    options = options or Options()
    series = release_series(releases, include_prereleases, options)
    visible = select_releases(releases, include_prereleases, options)
    if not visible:
        if any(not r.is_draft for r in releases):
            return "*No releases match the configured filters.*\n"
        return "*No releases have been published yet.*\n"
    # The release a shown one is compared with, even when it is not shown itself.
    older = {id(r): series[i + 1] for i, r in enumerate(series) if i + 1 < len(series)}

    latest = next((r for r in visible if not r.is_prerelease), None)
    level = release_heading_level(heading_level, options)
    chunks: list[tuple[github_releases.Release, str]] = []
    views: list[ReleaseView] = []
    for release in visible:
        view = build_view(
            release,
            pypi_name=pypi_name,
            heading_level=level,
            body_html=(bodies_html or {}).get(release.tag_name),
            previous=older.get(id(release)),
            is_latest=release is latest,
            breaking_keywords=options.breaking_keywords,
        )
        views.append(view)
        chunks.append((release, render_view(view, options)))

    if options.grouped:
        text = _render_groups(chunks, heading_level, options, latest)
    else:
        text = "\n\n".join(chunk for _, chunk in chunks)
    # Only the current release: older ones are covered by their own badge and
    # notes, and the summary is for whoever is about to upgrade.
    current = [v for v in views if v.is_latest]
    if options.breaking_summary and (summary := breaking_summary(current)):
        text = f"{summary}\n{text}"
    return text + "\n"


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
