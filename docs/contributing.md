# Contributing

You are welcome to come and bake delicious macaroons with us :)

This project uses [uv](https://docs.astral.sh/uv/) and
[prek](https://prek.j178.dev/).

## Set up a virtual environment

```console
uv sync
```

Use `uv sync --python=3.x` to work on a specific Python version. There is no need
to activate `.venv`, run project commands through `uv run` instead.

## Run the code quality tools

```console
# Run once
prek run --all-files

# Install the git hooks
prek install
```

## Run the tests

```console
uv run pytest
```

Coverage is enforced at 100% in CI. Locally you get a terminal report and a more
detailed HTML report in `htmlcov/index.html`.

## Build the documentation

```console
scripts/docs
```

This runs `mkdocs build --strict`. To preview the site with live reload, use
`uv run mkdocs serve`. The changelog page fetches the real releases from GitHub,
so set `GITHUB_TOKEN` if you hit rate limits.

## Hack around

Adapt the commands in `/scripts` to your liking.

## Releasing

Core contributors: bump `version` in `pyproject.toml`, then make a GitHub Release
with a matching tag (for example `1.0.0`). Publishing a release runs
`.github/workflows/publish_pypi.yml`, which builds the package and uploads it to PyPI.

## Documentation hosting

`.github/workflows/docs.yml` publishes the site to the `gh-pages` branch on every
push to `main` and whenever a release is published, edited or deleted (so the
changelog page stays current). Once, in the repository settings, set
**Pages > Source** to **Deploy from a branch** and pick `gh-pages` and `/ (root)`.

