# MkDocs ReleaseKit

[![PyPI](https://img.shields.io/pypi/v/mkdocs-releasekit?logo=pypi&logoColor=white)](https://pypi.org/project/mkdocs-releasekit/)
[![Python versions](https://img.shields.io/pypi/pyversions/mkdocs-releasekit?logo=pypi&logoColor=white)](https://pypi.org/project/mkdocs-releasekit/)
[![CI](https://img.shields.io/github/actions/workflow/status/sahiljhawar/mkdocs-releasekit/ci.yml?logo=github&branch=main)](https://github.com/sahiljhawar/mkdocs-releasekit/actions/workflows/ci.yml)
[![Docs](https://img.shields.io/github/actions/workflow/status/sahiljhawar/mkdocs-releasekit/docs.yml?branch=main&label=docs&logo=materialformkdocs&logoColor=white)](https://sahiljhawar.github.io/mkdocs-releasekit/)
[![License: MIT](https://img.shields.io/github/license/sahiljhawar/mkdocs-releasekit?logo=open-source-initiative&logoColor=white)](https://github.com/sahiljhawar/mkdocs-releasekit/blob/main/LICENSE)
[![Contributor Covenant](https://img.shields.io/badge/Contributor%20Covenant-v1.4%20adopted-ff69b4.svg)](https://github.com/sahiljhawar/mkdocs-releasekit/blob/main/docs/code-of-conduct.md)

Build a changelog page for [MkDocs](https://www.mkdocs.org/) from your repository's
[GitHub Releases](https://docs.github.com/en/github/administering-a-repository/about-releases).

This is a fork of the original
[Sphinx GitHub Changelog](https://github.com/ewjoachim/sphinx-github-changelog).
It is not related to the
[`mkdocs-github-changelog`](https://pypi.org/project/mkdocs-github-changelog/) package.

## Installation

```console
uv add --group docs mkdocs-releasekit
```

or with pip:

```console
pip install mkdocs-releasekit
```

## Usage

Enable the plugin in `mkdocs.yml`:

```yaml
plugins:
  - search
  - releasekit:
      github: https://github.com/you/your-project/releases  # optional
      pypi: https://pypi.org/project/your-project           # optional
```

Then add a marker to any page, for example `docs/changelog.md`:

```markdown
# Changelog

<!-- releasekit -->
```

At build time the marker is replaced by one section per release, newest first,
with links to GitHub (and PyPI) and the release notes.

## Features

- Release notes are rendered as GitHub Flavored Markdown, including alerts,
  `@mentions`, issue links, task lists and tables, using GitHub's own renderer
  (with a local fallback).
- The repository is detected from your git remotes when not configured.
- Works without a token for public repositories, and picks up a token from the
  plugin options, environment variables, git credentials or the `gh` CLI.
- Automatic retries when GitHub rate limits requests, and a disk cache so
  `mkdocs serve` reloads do not call GitHub every time.
- Optional exclusion of pre-releases. Draft releases are always skipped.
- Show only some releases: a limit, a range by tag or date, and tag patterns to
  include or exclude, also per marker.
- Optional layout features: latest, pre-release and breaking change badges,
  authors, compare links, release assets, a breaking changes summary, releases
  grouped by version with collapsible older groups, release notes in the table
  of contents, and custom Jinja2 release templates.

## Documentation

Full documentation, including all options, authentication and rendering modes, is
at <https://sahiljhawar.github.io/mkdocs-releasekit/>.

## Contributing

See the [contributing guide](https://github.com/sahiljhawar/mkdocs-releasekit/blob/main/docs/contributing.md) and the
[code of conduct](https://github.com/sahiljhawar/mkdocs-releasekit/blob/main/docs/code-of-conduct.md). To report a bug or get in touch, please
[open an issue](https://github.com/sahiljhawar/mkdocs-releasekit/issues/new).

## License

[MIT](https://github.com/sahiljhawar/mkdocs-releasekit/blob/main/LICENSE)
