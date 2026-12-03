# Configuration

All options are set under the `releasekit` entry in `mkdocs.yml`:

```yaml
plugins:
  - releasekit:
      github: https://github.com/you/your-project/releases
      pypi: https://pypi.org/project/your-project
      include_prereleases: true
      retries: 3
      heading_level: 2
      markdown_renderer: github
      cache: true
      cache_dir: .cache/releasekit
      cache_ttl: 600
      # Layout features, all off by default. See "Changelog layout".
      badges: false
      show_author: false
      show_compare: false
      show_assets: false
      breaking_summary: false
      group_by: none
      collapse_notes: false
      toc_depth: 0
      # Which releases to show, see "Selecting releases".
      limit: 10
      since: v1.0.0
      until: v2.0.0
      include_tags: [^v]
      exclude_tags: [rc\d+$]
      breaking_keywords: ['\bremoved\b']
```

| Option                | Default  | Description                                                                                                                     |
| --------------------- | -------- | ------------------------------------------------------------------------------------------------------------------------------- |
| `token`               | none     | GitHub API token. See [Authentication](authentication.md). Do **not** commit secrets.                                           |
| `github`              | detected | URL to the releases page of the repository. Detected from git remotes when unset. A marker argument overrides it.               |
| `pypi`                | none     | URL to the PyPI project, to link each release to PyPI. A marker argument overrides it.                                          |
| `include_prereleases` | `true`   | Set to `false` to exclude pre-releases. Draft releases are always excluded.                                                     |
| `retries`             | `3`      | Number of retries after HTTP 429 responses from the GitHub API, waiting exponentially longer each time, starting at 5 seconds. |
| `heading_level`       | `2`      | Level of each release heading (1 to 5). Headings in release notes are demoted so they nest below it.                            |
| `markdown_renderer`   | `github` | `github` or `local`. See [Markdown rendering](rendering.md).                                                                    |
| `cache`               | `true`   | Keep GitHub results on disk between builds. See [Caching](#caching).                                                            |
| `cache_dir`           | `.cache/releasekit` | Where the cache lives, relative to `mkdocs.yml`.                                                                     |
| `cache_ttl`           | `600`    | How many seconds the list of releases is reused. `0` always fetches it again.                                                   |
| `badges`              | `false`  | Label releases as latest, pre-release or breaking. See [Changelog layout](layout.md).                                           |
| `show_author`         | `false`  | Show who published each release.                                                                                                |
| `show_compare`        | `false`  | Link each release to a diff with the previous one.                                                                              |
| `show_assets`         | `false`  | List the files attached to each release.                                                                                        |
| `breaking_summary`    | `false`  | Show the breaking changes of the current release at the top.                                                                    |
| `group_by`            | `none`   | `none`, `major` or `minor`: group releases by version series.                                                                   |
| `collapse_older`      | unset    | With grouping, number of newest groups left open. The rest are folded.                                                          |
| `collapse_notes`      | `false`  | Fold the notes of every release except the latest.                                                                              |
| `toc_depth`           | `0`      | Deepest heading level of release notes listed in the page's table of contents.                                                  |
| `limit`               | unset    | Show at most this many releases. See [Selecting releases](selecting.md).                                                         |
| `since`               | unset    | Oldest release to show, as a tag or a date (`YYYY-MM-DD`).                                                                       |
| `until`               | unset    | Newest release to show, as a tag or a date.                                                                                      |
| `include_tags`        | none     | Regular expressions. Only releases whose tag matches one are shown.                                                              |
| `exclude_tags`        | none     | Regular expressions. Releases whose tag matches one are left out.                                                                |
| `breaking_keywords`   | none     | Regular expressions that mark a heading or list item as a breaking change. See [Changelog layout](layout.md#your-own-keywords).  |
| `template`            | none     | Jinja2 file used to lay out each release. See [Changelog layout](layout.md#custom-release-template).                             |

## Caching

Every build asks GitHub for the list of releases and, with the `github`
renderer, renders the release notes. To avoid repeating that on every
`mkdocs serve` reload, results are kept on disk in `cache_dir`:

- The list of releases is reused for `cache_ttl` seconds (10 minutes by
  default). A release you publish or edit shows up once that time has passed.
  Set `cache_ttl: 0` to always fetch it.
- Rendered release notes are stored under a hash of their content, so they are
  reused until the notes change, and never go stale.

Tokens are never written to disk: cache files are named after a hash.

Add the cache folder to your `.gitignore`:

```text
.cache
```

In CI the cache folder starts empty, so a fresh build always fetches the
current releases. To turn the cache off entirely, set `cache: false`.

## GitHub Enterprise

For repositories hosted on GitHub Enterprise Server, use the full releases URL of
your instance, for example `https://github.example.com/org/repo/releases`. The
API endpoints are derived as `https://github.example.com/api/v3`.
