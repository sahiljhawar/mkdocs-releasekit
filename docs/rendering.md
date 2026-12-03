# Markdown rendering

Release notes are written in GitHub Flavored Markdown (GFM). The plugin offers
two ways to turn them into HTML, selected with the `markdown_renderer` option.

## `github` (default)

All the release notes of a changelog are rendered together in a single call to
GitHub's `POST /markdown` endpoint, with the repository passed as context. The
result is exactly what you see on GitHub:

- alerts such as `> [!TIP]` and `> [!WARNING]` (the plugin adds a small
  stylesheet so they look like they do on GitHub),
- `@mentions`, `#123` issue and pull request references, and commit SHAs,
- task lists, tables, strikethrough and emoji,
- syntax highlighted code blocks,
- collapsible `<details>` sections.

Headings in release notes receive stable ids of the form
`release-<version>-<heading>`, so they can be linked to.

If the call fails (offline, rate limited), the plugin logs a warning and falls
back to `local` rendering instead of failing the build.

!!! note "Rate limits"
    Rendering counts towards GitHub's API limits: 60 requests per hour without a
    token, 5,000 with one (see [Rate limits](authentication.md#rate-limits)).
    Rendered notes are kept in the [disk cache](configuration.md#caching) and
    reused until the release notes change, so rebuilds and `mkdocs serve`
    reloads do not call it again.

## `local`

The notes are emitted as Markdown and rendered by MkDocs itself. No request is
made other than the one that fetches the releases. To get close to GitHub's
output, enable some extensions in `mkdocs.yml`:

```yaml
plugins:
  - releasekit:
      markdown_renderer: local

markdown_extensions:
  - tables
  - pymdownx.tilde
  - pymdownx.tasklist
  - pymdownx.magiclink:
      repo_url_shorthand: true
      user: you
      repo: your-project
```

GitHub alerts (`> [!TIP]`) are converted to admonitions (`note`, `tip`, `info`,
`warning` and `danger` for `NOTE`, `TIP`, `IMPORTANT`, `WARNING` and `CAUTION`),
and the `admonition` extension is switched on for you.
