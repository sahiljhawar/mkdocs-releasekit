# MkDocs ReleaseKit

MkDocs ReleaseKit is a [MkDocs](https://www.mkdocs.org/) plugin that
builds a changelog page from a repository's
[GitHub Releases](https://docs.github.com/en/github/administering-a-repository/about-releases).

This is a fork of the original
[Sphinx GitHub Changelog](https://github.com/ewjoachim/sphinx-github-changelog).

## Quick start

Install the plugin:

```console
uv add --group docs mkdocs-releasekit
```

or with pip:

```console
pip install mkdocs-releasekit
```

Enable it in `mkdocs.yml`:

```yaml
plugins:
  - search
  - releasekit:
      github: https://github.com/you/your-project/releases
      pypi: https://pypi.org/project/your-project
```

Add a marker where the changelog should appear, for example in
`docs/changelog.md`:

```markdown
# Changelog

<!-- releasekit -->
```

See the [changelog of this very project](changelog.md) for the end result.

## Why?

On the way to continuous delivery, it is important to be able to release easily.
One of the criteria for easy releases is that a release does not require a commit
and a pull request. Release pull requests usually do two things:

- change the version,
- update the changelog (if you keep one, and let's assume you do).

Commitless releases need a way to store the version and the changelog as close as
possible to the code, but actually **not in** the code.

Setting the version aside, this plugin handles the changelog part. The best
solution we have found is to store the changelog in the body of GitHub Releases.
That is very practical for maintainers, but it may not be the first place people
look. They tend to expect the changelog to be in the repository or in the built
documentation.

Keeping a `CHANGELOG.md` has its own problems:

- If each pull request adds a line, you will run into countless merge conflicts,
  and the changelog does not tell you which contribution belongs to which release.
- If the changelog is edited at release time, you are no longer doing commitless
  releases.

Instead, `CHANGELOG.md` can simply hold a *link* to the changelog in your built
documentation, and the plugin keeps that page in sync with your GitHub Releases.
