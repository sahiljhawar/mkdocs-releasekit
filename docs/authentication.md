# Authentication

The plugin uses the GitHub REST API to fetch your releases and, with the default
`github` renderer, to render their notes. For a public repository this works
without a token, but GitHub's rate limits for anonymous requests are low, so a
token is recommended for any build that runs regularly. A private repository
always needs one.

## Rate limits

GitHub limits how many API requests can be made per hour:

| Who is asking                                 | Limit                            |
| --------------------------------------------- | -------------------------------- |
| No token (anonymous)                          | 60 per hour, per IP address      |
| A personal access token                       | 5,000 per hour, for your account |
| The `github.token` of a GitHub Actions run    | 1,000 per hour, per repository   |

Anonymous limits are shared by everything behind the same IP address. On shared
build services, such as Read the Docs, other projects may already have used them
up before your build starts.

### Requests per build

For each `<!-- releasekit -->` marker, one build makes:

- one request per 100 releases to fetch the list, plus one more to find its end
  (so 2 requests for a project with fewer than 100 releases),
- one request to render all the release notes, with the `github` renderer only.

The [disk cache](configuration.md#caching) reuses these results between builds,
so `mkdocs serve` reloads do not repeat them. A fresh CI build starts with an
empty cache and makes them all.

### When a limit is reached

- **HTTP 429** (too many requests in a short time): the plugin waits and retries,
  up to `retries` times, starting at 5 seconds and doubling each time.
- **HTTP 403** (the hourly limit is used up): retrying would not help until the
  hour resets. Without a token, the page shows a notice explaining how to add
  one (see [below](#when-no-token-is-available)). With a token, the build fails
  with the error from GitHub.
- If only the rendering request fails, the release notes are rendered locally
  instead, and the build carries on with a warning.

## Where the token comes from

The plugin looks for a token in this order:

1. the `token` option of the plugin in `mkdocs.yml` (please do **not** commit secrets),
2. the `MKDOCS_RELEASEKIT_TOKEN` environment variable,
3. the `GITHUB_TOKEN` environment variable,
4. your `git` configuration, through
   [git's credential system](https://git-scm.com/docs/git-credential),
5. the `gh` command, through
   [`gh auth token`](https://cli.github.com/manual/gh_auth_token).

On your own machine, if you are logged in with `gh auth login` or git already has
GitHub credentials, you do not need to do anything.

## Getting a token

Use a fine-grained personal access token:

1. On GitHub, open **Settings > Developer settings > Personal access tokens >
   Fine-grained tokens**, and click **Generate new token**.
2. Give it a name, such as `docs changelog`, and an expiration date.
3. Under **Repository access**:
    - for a public repository, choose **Public repositories**. The token then
      has read-only access to public data and needs no permissions;
    - for a private repository, choose **Only select repositories**, pick the
      repository, and under **Permissions** give **Contents** read-only access.
4. Click **Generate token** and copy it. GitHub only shows it once.

A classic token also works: for a public repository leave every scope unticked,
for a private one tick `repo`.

The same token is used for fetching releases and for rendering the notes, so one
token is all you need.

## Using the token

### GitHub Actions

You do not need to create a token: pass the one every workflow run gets.

```yaml
- name: Build documentation
  run: uv run mkdocs build --strict
  env:
    MKDOCS_RELEASEKIT_TOKEN: ${{ github.token }}
```

### Read the Docs

Read the Docs provides no GitHub token, and its builds share IP addresses with
other projects, so anonymous requests are often already rate limited. Create a
token as described above, then in your Read the Docs project open
**Settings > Environment variables** and add `MKDOCS_RELEASEKIT_TOKEN`, with
**Public** left unticked. See [Read the Docs](readthedocs.md) for the full setup.

### Other CI services

Store the token as a secret in your CI service and expose it to the docs build as
the `MKDOCS_RELEASEKIT_TOKEN` environment variable.

### Locally

```console
export MKDOCS_RELEASEKIT_TOKEN=github_pat_...
uv run mkdocs serve
```

## When no token is available

If the API call fails without a token, the page shows a warning explaining how to
provide one instead of failing the build. When `changelog-url` is given on the
marker, a link to the published changelog is shown as well. If a token was used
and the call still fails, the build fails with a clear error. That includes a
token found through git or the `gh` command, since the problem is then something
other than a missing token.
