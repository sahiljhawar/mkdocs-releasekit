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
