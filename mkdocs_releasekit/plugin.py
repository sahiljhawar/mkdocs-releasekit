from __future__ import annotations

import logging
import os
import pathlib
import re
import shlex
from typing import Any

from mkdocs.config import config_options as c
from mkdocs.config.base import Config
from mkdocs.exceptions import PluginError
from mkdocs.plugins import BasePlugin

from . import cache, credentials, exceptions, github_releases, render, urls

log = logging.getLogger("mkdocs.plugins.releasekit")

# <!-- releasekit github=https://github.com/o/r/releases pypi=... -->
MARKER_RE = re.compile(r"<!--\s*releasekit(?P<args>(?:\s[^>]*?)?)\s*-->")
ALLOWED_ARGS = {"github", "pypi", "changelog-url", "heading-level"}

# Markers shown as examples in code must be left alone.
_FENCED_CODE_RE = re.compile(
    r"^ {0,3}(?P<fence>`{3,}|~{3,})[^\n]*\n.*?(?:^ {0,3}(?P=fence)[`~]*[ \t]*$|\Z)",
    re.MULTILINE | re.DOTALL,
)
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
        self._disk: cache.DiskCache | None = None
        if self.config.cache:
            config_file = config.get("config_file_path")
            base = pathlib.Path(config_file).parent if config_file else pathlib.Path()
            self._disk = cache.DiskCache(
                base / self.config.cache_dir, ttl=self.config.cache_ttl
            )
        return config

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
            bodies_html = self._render_bodies(params, releases, heading_level, token)
        return render.render_changelog(
            releases,
            pypi_name=pypi_name,
            include_prereleases=self.config.include_prereleases,
            heading_level=heading_level,
            bodies_html=bodies_html,
        )

    def _render_bodies(
        self,
        params: urls.GitHubParams,
        releases: list[github_releases.Release],
        heading_level: int,
        token: str | None,
    ) -> dict[str, str] | None:
        """Render all release bodies with one GitHub API call.

        Returns None (meaning: fall back to local rendering) on failure.
        """
        wanted = [
            r
            for r in releases
            if not r.is_draft
            and (self.config.include_prereleases or not r.is_prerelease)
        ]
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
        return {
            r.tag_name: render.clean_html(
                piece, anchor_prefix=render.make_id(r.tag_name.removeprefix("v"))
            )
            for r, piece in zip(wanted, pieces, strict=True)
        }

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

        return MARKER_RE.sub(replace, markdown)
