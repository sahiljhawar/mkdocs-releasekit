# Getting started

## Installation

```console
uv add --group docs mkdocs-releasekit
```

or with pip:

```console
pip install mkdocs-releasekit
```

## Enable the plugin

Add `releasekit` to the `plugins` list of your `mkdocs.yml`. Setting
`plugins` replaces MkDocs' defaults, so list `search` again if you use it.

```yaml
plugins:
  - search
  - releasekit
```

## Add the marker

Put this marker in any Markdown page:

```markdown
<!-- releasekit -->
```

At build time it is replaced by one section per release, newest first. Each
section has a heading, the publication date, links to the GitHub release (and to
PyPI if configured) and the release notes.

The marker accepts optional overrides, which is useful when one site documents
several repositories:

```markdown
<!-- releasekit github=https://github.com/you/your-project/releases pypi=https://pypi.org/project/your-project changelog-url=https://your-project.example.org/changelog/ heading-level=3 -->
```

| Argument        | Description                                                                                         |
| --------------- | --------------------------------------------------------------------------------------------------- |
| `github`        | URL to the releases page of the repository.                                                         |
| `pypi`          | URL to the PyPI project, which adds a PyPI link to each release.                                    |
| `changelog-url` | URL to the built changelog, shown only if the GitHub API cannot be reached and no token is found.  |
| `heading-level` | Level of each release heading (1 to 5). Headings in release notes are demoted below it.             |
| `limit`         | Show at most this many releases. See [Selecting releases](selecting.md).                            |
| `since`         | Oldest release to show, as a tag or a date.                                                         |
| `until`         | Newest release to show, as a tag or a date.                                                         |
| `include-tags`  | Regular expression. Only releases whose tag matches are shown.                                      |
| `exclude-tags`  | Regular expression. Releases whose tag matches are left out.                                        |

Each argument is a specific URL rather than a bare name on purpose. People who
browse the unbuilt Markdown, for instance on GitHub, still see links to the pages
that hold the information.

## Repository detection

If `github` is not set, the repository is detected from your git remotes, trying
`upstream` first and then `origin`. Set `github` explicitly when the documentation
is built outside a git checkout, or when the documentation repository is not the
one you release from.

## Anchors

Each release gets an anchor of the form `release-<version>`, with any leading `v`
removed. For example `changelog/#release-1-0-0` points at version 1.0.0 of a page
named `changelog.md`.
