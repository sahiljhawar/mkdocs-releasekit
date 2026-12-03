# Authentication

The plugin uses the GitHub Releases REST API to retrieve the changelog.

For public repositories this usually works without authentication, but GitHub
applies IP-based rate limits, which can make builds flaky. After an HTTP 429
response the plugin retries automatically, as controlled by the `retries` option.
Private repositories, and builds that are rate limited, need a GitHub token.

## Where the token comes from

The plugin looks for a token in this order:

1. the `token` option of the plugin in `mkdocs.yml` (please do **not** commit secrets),
2. the `MKDOCS_RELEASEKIT_TOKEN` environment variable,
3. the `GITHUB_TOKEN` environment variable,
4. your `git` configuration, through
   [git's credential system](https://git-scm.com/docs/git-credential),
5. the `gh` command, through
   [`gh auth token`](https://cli.github.com/manual/gh_auth_token).

## GitHub Actions

Pass the token explicitly as an environment variable:

```yaml
- name: Build documentation
  run: mkdocs build --strict
  env:
    MKDOCS_RELEASEKIT_TOKEN: ${{ github.token }}
```

## Creating a token

If your build environment cannot use anonymous access reliably, create a personal
access token. For a public repository the token needs no special access, so you
can untick every scope. For private and internal repositories it must have the
`repo` scope (classic tokens) or `contents: read` access (fine-grained tokens).

## When no token is available

If the API call fails without a token, the page shows a warning explaining how to
provide one instead of failing the build. When `changelog-url` is given on the
marker, a link to the published changelog is shown as well. If a token was used
and the call still fails, the build fails with a clear error. That includes a
token found through git or the `gh` command, since the problem is then something
other than a missing token.

!!! note
    Rendering release notes with GitHub (the default, see
    [Markdown rendering](rendering.md)) uses the same token. Without one, GitHub
    limits that endpoint to 60 requests per hour.
