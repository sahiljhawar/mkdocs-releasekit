# Read the Docs

This page shows how to build a MkDocs site that uses this plugin on
[Read the Docs](https://about.readthedocs.com/).

## 1. Add the plugin to your docs dependencies

```console
uv add --group docs mkdocs-releasekit
```

Commit the updated `pyproject.toml` and `uv.lock`.

## 2. Add `.readthedocs.yaml`

Create `.readthedocs.yaml` at the root of your repository:

```yaml
version: 2

build:
  os: ubuntu-26.04
  tools:
    python: "3.14"

python:
  install:
    - method: uv
      command: sync
      groups:
        - docs

mkdocs:
  configuration: mkdocs.yml
  fail_on_warning: true
```

Read the Docs runs `uv sync --group docs` for you and respects your `uv.lock`.
`fail_on_warning: true` is the same as `mkdocs build --strict`. See the
[configuration file reference](https://docs.readthedocs.com/platform/en/stable/config-file/v2.html)
for every option.

## 3. Set the repository in `mkdocs.yml`

```yaml
plugins:
  - releasekit:
      github: https://github.com/you/your-project/releases
```

Without it the plugin detects the repository from your git remotes, but setting
it is more reliable on a build server.

## 4. Add `MKDOCS_RELEASEKIT_TOKEN`

Read the Docs provides no GitHub token, and its build servers share IP
addresses, so anonymous GitHub requests are often already
[rate limited](authentication.md#rate-limits). When that happens, the changelog
page shows a warning instead of your releases.

1. [Create a GitHub token](authentication.md#getting-a-token). For a public
   repository it needs no permissions.
2. In your Read the Docs project, open **Settings > Environment variables** and
   click **Add variable**.
3. Set **Name** to `MKDOCS_RELEASEKIT_TOKEN` and **Value** to your token.
4. Leave **Public** unticked, so builds of pull requests from other people cannot
   read it.
5. Click **Add variable**.

The value cannot be viewed again later. To change it, delete the variable and
add it again. See [Authentication](authentication.md) for how the token is used.

## 5. Rebuild when releases change

Read the Docs builds when you push commits or tags, not when you publish or edit
a GitHub Release, so the changelog would go stale. A small workflow can trigger a
rebuild through the Read the Docs API:

1. Create a Read the Docs API token at
   <https://app.readthedocs.org/accounts/tokens/>
   (<https://app.readthedocs.com/accounts/tokens/> for Read the Docs Business).
2. In your GitHub repository, add it as a secret named `READTHEDOCS_TOKEN`
   (**Settings > Secrets and variables > Actions**).
3. Add `.github/workflows/readthedocs.yml`, replacing `your-project` with your
   Read the Docs project slug:

```yaml
name: Rebuild Read the Docs

on:
  release:
    types: [published, edited, deleted]

permissions: {}

jobs:
  rebuild:
    runs-on: ubuntu-latest
    steps:
      - name: Trigger a build of the latest docs
        run: |
          curl --fail --silent --show-error -X POST \
            -H "Authorization: Token $READTHEDOCS_TOKEN" \
            https://app.readthedocs.org/api/v3/projects/your-project/versions/latest/builds/
        env:
          READTHEDOCS_TOKEN: ${{ secrets.READTHEDOCS_TOKEN }}
```

To also rebuild other versions, such as `stable`, repeat the `curl` line with
that version's slug.

## Versions

Each Read the Docs version is built from its own commit, but the changelog is
fetched from GitHub at build time. Every version, old ones included, lists all
releases published when it was last built.
