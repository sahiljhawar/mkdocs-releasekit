from __future__ import annotations

import dataclasses
import html
import logging
import os
import pathlib
import re
import shlex
from typing import TYPE_CHECKING, Any

from mkdocs.config import config_options as c
from mkdocs.config.base import Config
from mkdocs.exceptions import ConfigurationError, PluginError
from mkdocs.plugins import BasePlugin
from mkdocs.structure.files import File
from mkdocs.structure.toc import get_toc

from . import cache, credentials, exceptions, github_releases, render, urls

if TYPE_CHECKING:
    from mkdocs.structure.toc import _TocToken

log = logging.getLogger("mkdocs.plugins.releasekit")

# <!-- releasekit github=https://github.com/o/r/releases pypi=... -->
MARKER_RE = re.compile(r"<!--\s*releasekit(?P<args>(?:\s[^>]*?)?)\s*-->")
ALLOWED_ARGS = {
    "github",
    "pypi",
    "changelog-url",
    "heading-level",
    "limit",
    "since",
    "until",
    "include-tags",
    "exclude-tags",
}

# Markers shown as examples in code must be left alone.
_FENCED_CODE_RE = re.compile(
    r"^ {0,3}(?P<fence>`{3,}|~{3,})[^\n]*\n.*?(?:^ {0,3}(?P=fence)[`~]*[ \t]*$|\Z)",
    re.MULTILINE | re.DOTALL,
)
_HEADING_RE = re.compile(r"<h([1-6])\b([^>]*)>(.*?)</h\1>", re.DOTALL)
_ID_ATTR_RE = re.compile(r'\bid="([^"]+)"')
_TAG_RE = re.compile(r"<[^>]+>")
_PERMALINK_RE = re.compile(r'<a\b[^>]*\bclass="headerlink"[^>]*>.*?</a>', re.DOTALL)
CSS_URI = "assets/stylesheets/releasekit.css"
_INLINE_CODE_RE = re.compile(
    r"(?<!`)(?P<ticks>`+)(?!`)(?:(?!\n[ \t]*\n).)+?(?<!`)(?P=ticks)(?!`)", re.DOTALL
)


def code_spans(markdown: str) -> list[tuple[int, int]]:
    """Character ranges of fenced code blocks and inline code in ``markdown``."""
    spans = [m.span() for m in _FENCED_CODE_RE.finditer(markdown)]
    for m in _INLINE_CODE_RE.finditer(markdown):
        if not any(start <= m.start() < end for start, end in spans):
            spans.append(m.span())
    return spans


class ReleaseKitConfig(Config):
    token = c.Optional(c.Type(str))
    github = c.Optional(c.Type(str))
    pypi = c.Optional(c.Type(str))
    include_prereleases = c.Type(bool, default=True)
    retries = c.Type(int, default=3)
    heading_level = c.Choice((1, 2, 3, 4, 5), default=2)
    # "github": render release notes with GitHub's own GFM renderer (exact
    # fidelity: alerts, mentions, issue links, task lists, ...). Falls back to
    # "local" if the API call fails.
    # "local": emit the release notes as Markdown and let MkDocs render them
    # (configure pymdownx extensions for best GFM coverage).
    markdown_renderer = c.Choice(("github", "local"), default="github")
    # Disk cache, shared between builds (mainly so `mkdocs serve` reloads do not
    # call GitHub every time). The directory is relative to mkdocs.yml.
    cache = c.Type(bool, default=True)
    cache_dir = c.Type(str, default=".cache/releasekit")
    # How long, in seconds, the list of releases is reused. Rendered release
    # notes are keyed by their content and never expire.
    cache_ttl = c.Type(int, default=600)

    # Layout features, all off by default. See the "Changelog layout" docs.
    # "Latest", "Pre-release" and "Breaking changes" badges on each release.
    badges = c.Type(bool, default=False)
    show_author = c.Type(bool, default=False)
    # Link each release to a GitHub comparison with the previous one.
    show_compare = c.Type(bool, default=False)
    show_assets = c.Type(bool, default=False)
    # A collapsed block at the top with the breaking changes of the current release.
    breaking_summary = c.Type(bool, default=False)
    # Fold the notes of every release except the latest.
    collapse_notes = c.Type(bool, default=False)
    group_by = c.Choice(("none", "major", "minor"), default="none")
    # With grouping: how many of the newest groups stay open, the rest being
    # collapsed. Unset means groups are not collapsible.
    collapse_older = c.Optional(c.Type(int))
    # Deepest heading level (1 to 6) of release notes listed in the page's table
    # of contents. 0 keeps release notes out of it.
    toc_depth = c.Choice((0, 1, 2, 3, 4, 5, 6), default=0)
    # Which releases to show. A marker can override each of them.
    limit = c.Optional(c.Type(int))
    since = c.Optional(c.Type(str))
    until = c.Optional(c.Type(str))
    include_tags = c.ListOfItems(c.Type(str), default=[])
    exclude_tags = c.ListOfItems(c.Type(str), default=[])
    # Extra regular expressions that mark a heading or list item as breaking.
    breaking_keywords = c.ListOfItems(c.Type(str), default=[])
    # A Jinja2 template, relative to mkdocs.yml, used for each release.
    template = c.Optional(c.File(exists=True))


def parse_marker_args(raw: str) -> dict[str, str]:
    args: dict[str, str] = {}
    for item in shlex.split(raw):
        key, sep, value = item.partition("=")
        if not sep or key not in ALLOWED_ARGS:
            raise exceptions.ChangelogError(
                f"Invalid releasekit marker argument {item!r}. "
                f"Expected key=value with key in {sorted(ALLOWED_ARGS)}"
            )
        args[key] = value
    return args


class ReleaseKitPlugin(BasePlugin[ReleaseKitConfig]):
    def on_config(self, config: Any, **kwargs: Any):
        # Environment variables are fallbacks for unset options.
        if self.config.token is None:
            self.config.token = os.environ.get(
                "MKDOCS_RELEASEKIT_TOKEN"
            ) or os.environ.get("GITHUB_TOKEN")
        self._cache: dict[str, list[github_releases.Release]] = {}
        self._html_cache: dict[str, list[str]] = {}
        self._tokens: dict[str, str | None] = {}
        self._note_ids: set[str] = set()
        self._pages: set[str] = set()
        self._disk: cache.DiskCache | None = None
        try:
            self._options = self._build_options()
        except exceptions.ChangelogError as exc:
            raise ConfigurationError(f"releasekit: {exc}") from exc
        self._configure_site(config)
        if self.config.cache:
            config_file = config.get("config_file_path")
            base = pathlib.Path(config_file).parent if config_file else pathlib.Path()
            self._disk = cache.DiskCache(
                base / self.config.cache_dir, ttl=self.config.cache_ttl
            )
        return config

    def _build_options(self) -> render.Options:
        if self.config.limit is not None and self.config.limit < 1:
            raise exceptions.ChangelogError("limit must be 1 or more.")
        return render.Options(
            badges=self.config.badges,
            author=self.config.show_author,
            compare=self.config.show_compare,
            assets=self.config.show_assets,
            breaking_summary=self.config.breaking_summary,
            group_by=self.config.group_by,
            collapse_older=self.config.collapse_older,
            collapse_notes=self.config.collapse_notes,
            template=(
                render.load_template(self.config.template)
                if self.config.template
                else None
            ),
            limit=self.config.limit,
            since=self.config.since,
            until=self.config.until,
            include_tags=render.compile_patterns(
                self.config.include_tags, "include_tags"
            ),
            exclude_tags=render.compile_patterns(
                self.config.exclude_tags, "exclude_tags"
            ),
            breaking_keywords=render.compile_patterns(
                self.config.breaking_keywords, "breaking_keywords"
            ),
        )

    def _styled(self) -> bool:
        o = self._options
        # Alerts rendered by GitHub need styling too.
        return (
            o.badges
            or o.assets
            or o.breaking_summary
            or o.grouped
            or o.collapse_notes
            or self.config.markdown_renderer == "github"
        )

    def _configure_site(self, config: Any) -> None:
        """Enable what the layout features need from MkDocs and the theme."""
        extensions = config.get("markdown_extensions")
        if isinstance(extensions, list):
            wanted = []
            collapsing = (
                self._options.collapse_older is not None and self._options.grouped
            )
            if (
                collapsing
                or self._options.breaking_summary
                or self._options.collapse_notes
            ):
                wanted.append(("md_in_html", ("md_in_html",)))
            # Local rendering turns GitHub alerts into admonitions.
            if self.config.markdown_renderer == "local":
                wanted.append(
                    ("admonition", ("admonition", "pymdownx.blocks.admonition"))
                )
            for name, accepted in wanted:
                if not any(a in extensions for a in accepted):
                    extensions.append(name)
        extra_css = config.get("extra_css")
        if self._styled() and isinstance(extra_css, list) and CSS_URI not in extra_css:
            extra_css.append(CSS_URI)

    def on_files(self, files: Any, config: Any, **kwargs: Any):
        if self._styled():
            css = (pathlib.Path(__file__).parent / "releasekit.css").read_text("utf-8")
            files.append(File.generated(config, CSS_URI, content=css))
        return files

    def _resolve_token(self, params: urls.GitHubParams) -> str | None:
        """The configured token, or one found by the credential helpers."""
        if self.config.token:
            return self.config.token
        if params.hostname not in self._tokens:
            try:
                token = credentials.get_github_token(host=params.hostname)
            except exceptions.CouldNotExtract:
                token = None
            self._tokens[params.hostname] = token
        return self._tokens[params.hostname]

    def _fetch(
        self, params: urls.GitHubParams, token: str | None
    ) -> list[github_releases.Release]:
        key = cache.make_key(params.releases_api_url, token)
        if key not in self._cache:
            releases = self._disk.get_releases(key) if self._disk else None
            if releases is None:
                releases = list(
                    github_releases.extract_releases(
                        github_params=params,
                        token=token,
                        retries=self.config.retries,
                    )
                )
                if self._disk:
                    self._disk.set_releases(key, releases)
            self._cache[key] = releases
        return self._cache[key]

    def _options_for(self, args: dict[str, str]) -> render.Options:
        """The options of one marker: the plugin options, with its overrides."""
        changes: dict[str, Any] = {}
        if "limit" in args:
            try:
                limit = int(args["limit"])
            except ValueError:
                limit = 0
            if limit < 1:
                raise exceptions.ChangelogError(
                    f"Invalid limit {args['limit']!r}: expected a number of 1 or more."
                )
            changes["limit"] = limit
        for name in ("since", "until"):
            if name in args:
                changes[name] = args[name]
        for name in ("include-tags", "exclude-tags"):
            if name in args:
                changes[name.replace("-", "_")] = render.compile_patterns(
                    [args[name]], name
                )
        return (
            dataclasses.replace(self._options, **changes) if changes else self._options
        )

    def _heading_level(self, args: dict[str, str]) -> int:
        raw = args.get("heading-level")
        if raw is None:
            return int(self.config.heading_level)
        try:
            level = int(raw)
        except ValueError:
            level = 0
        if not 1 <= level <= 5:
            raise exceptions.ChangelogError(
                f"Invalid heading-level {raw!r}: expected a number from 1 to 5."
            )
        return level

    def compute(self, args: dict[str, str]) -> str:
        github = args.get("github") or self.config.github
        try:
            params = urls.extract_github_params(github)
        except (exceptions.CouldNotExtract, ExceptionGroup, OSError) as exc:
            raise exceptions.ChangelogError(
                "No GitHub release URL provided and unable to determine it from "
                "git remotes. Please provide a GitHub release URL in the format "
                "(https://github.com/:owner/:repo/releases) using the `github` "
                "plugin option or marker argument."
            ) from exc
        except Exception as exc:  # subprocess.CalledProcessError and friends
            raise exceptions.ChangelogError(
                f"Could not determine GitHub repository: {exc}"
            ) from exc

        heading_level = self._heading_level(args)
        options = self._options_for(args)
        note_level = render.release_heading_level(heading_level, options)
        pypi_name = render.extract_pypi_package_name(
            args.get("pypi") or self.config.pypi
        )
        token = self._resolve_token(params)
        try:
            releases = self._fetch(params, token)
        except exceptions.GitHubAPIError:
            # Only an anonymous failure gets the "provide a token" notice. With
            # a token the problem is something else, so fail loudly.
            if token:
                raise
            return render.no_token_notice(args.get("changelog-url"))

        bodies_html = None
        if self.config.markdown_renderer == "github":
            wanted = render.select_releases(
                releases, self.config.include_prereleases, options
            )
            bodies_html = self._render_bodies(params, wanted, note_level, token)
        return render.render_changelog(
            releases,
            pypi_name=pypi_name,
            include_prereleases=self.config.include_prereleases,
            heading_level=heading_level,
            bodies_html=bodies_html,
            options=options,
        )

    def _render_bodies(
        self,
        params: urls.GitHubParams,
        wanted: list[github_releases.Release],
        heading_level: int,
        token: str | None,
    ) -> dict[str, str] | None:
        """Render all release bodies with one GitHub API call.

        Returns None (meaning: fall back to local rendering) on failure.
        """
        if not wanted:
            return {}
        bodies = [render.prepare_body(r, heading_level) for r in wanted]
        text = render.join_bodies(bodies)
        key = cache.make_key(params.rest_api_url, params.owner, params.repo, text)
        try:
            if key not in self._html_cache:
                pieces = self._disk.get_html(key) if self._disk else None
                if pieces is None or len(pieces) != len(wanted):
                    html = github_releases.render_markdown(params, text, token)
                    pieces = render.split_html(html, len(wanted))
                    if self._disk:
                        self._disk.set_html(key, pieces)
                self._html_cache[key] = pieces
            pieces = self._html_cache[key]
        except exceptions.ChangelogError as exc:
            log.warning(
                "Could not render release notes with GitHub, falling back to "
                "local Markdown rendering: %s",
                exc,
            )
            return None
        cleaned = {
            r.tag_name: render.clean_html(
                piece, anchor_prefix=render.make_id(r.tag_name.removeprefix("v"))
            )
            for r, piece in zip(wanted, pieces, strict=True)
        }
        for body in cleaned.values():
            self._note_ids.update(
                m.group(1)
                for h in _HEADING_RE.finditer(body)
                if (m := _ID_ATTR_RE.search(h.group(2)))
            )
        return cleaned

    def on_page_markdown(self, markdown: str, page: Any, config: Any, files: Any):
        if not MARKER_RE.search(markdown):
            return markdown
        spans = code_spans(markdown)

        def replace(match: re.Match[str]) -> str:
            if any(start <= match.start() < end for start, end in spans):
                return match.group(0)
            try:
                return self.compute(parse_marker_args(match.group("args")))
            except exceptions.ChangelogError as exc:
                src = getattr(getattr(page, "file", None), "src_path", "?")
                raise PluginError(f"releasekit ({src}): {exc}") from exc

        out = MARKER_RE.sub(replace, markdown)
        if out != markdown:
            self._pages.add(getattr(getattr(page, "file", None), "src_uri", ""))
        return out

    def on_page_content(self, html_text: str, page: Any, config: Any, files: Any):
        """List release note headings in the page's table of contents.

        Notes rendered by GitHub are raw HTML, which the toc extension skips.
        """
        if self._note_ids and getattr(page.file, "src_uri", "") in self._pages:
            self._rebuild_toc(html_text, page)
        return html_text

    def _rebuild_toc(self, html_text: str, page: Any) -> None:
        known: dict[str, Any] = {}
        pending = list(page.toc.items)
        while pending:
            link = pending.pop()
            known[link.id] = link
            pending.extend(link.children)

        roots: list[_TocToken] = []
        stack: list[_TocToken] = []
        for m in _HEADING_RE.finditer(html_text):
            level, attrs, inner = int(m.group(1)), m.group(2), m.group(3)
            id_match = _ID_ATTR_RE.search(attrs)
            if not id_match:
                continue
            ident = id_match.group(1)
            if ident in self._note_ids:
                if level > self.config.toc_depth:
                    continue
                name = html.unescape(
                    _TAG_RE.sub("", _PERMALINK_RE.sub("", inner))
                ).strip()
            elif ident in known:
                name = known[ident].title
            else:
                continue
            node: _TocToken = {
                "level": level,
                "id": ident,
                "name": name,
                "children": [],
            }
            while stack and stack[-1]["level"] >= level:
                stack.pop()
            (stack[-1]["children"] if stack else roots).append(node)
            stack.append(node)
        page.toc = get_toc(roots)
