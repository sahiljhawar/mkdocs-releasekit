# Selecting releases

By default the changelog shows every release, newest first. These options pick
which ones to show. Draft releases are never shown, and `include_prereleases`
(see [Configuration](configuration.md)) leaves out pre-releases.

```yaml
plugins:
  - releasekit:
      limit: 10
      since: v1.2.0
      until: v2.4.0
      include_tags:
        - ^v\d
      exclude_tags:
        - rc\d+$
```

| Option         | Meaning                                                                   |
| -------------- | ------------------------------------------------------------------------- |
| `limit`        | Show at most this many releases, the newest ones.                         |
| `since`        | Oldest release to show, as a tag or a date. Newer releases are kept.      |
| `until`        | Newest release to show, as a tag or a date. Older releases are kept.      |
| `include_tags` | Only show releases whose tag matches one of these regular expressions.    |
| `exclude_tags` | Leave out releases whose tag matches one of these regular expressions.    |

The steps are applied in this order: drafts and pre-releases, `include_tags`,
`exclude_tags`, then `since` and `until`, and finally `limit`.

## Tags and dates

`since` and `until` take either the tag of a release or a date written as
`YYYY-MM-DD`. A leading `v` is optional, so `v1.2.0` and `1.2.0` are the same.
Both ends are included.

```yaml
since: 2025-01-01   # everything published on or after that day
until: v2.0.0       # v2.0.0 and everything before it
```

A tag has to belong to a release that is part of the changelog. A tag that is
unknown, or that the other options leave out, stops the build with an error
that names the option, so a typo does not silently show the wrong releases.

The releases come from GitHub newest first, and `since` and `until` follow that
order. Two bounds that cross each other give an empty changelog.

## Regular expressions

`include_tags` and `exclude_tags` are lists of regular expressions. They are
searched anywhere in the tag and ignore case, so anchor them when needed
(`^v`, `rc\d+$`). A release is shown when it matches at least one `include_tags`
entry and none of the `exclude_tags`.

This is how to show one package of a repository that releases several, with
tags such as `core-v1.4.0` and `cli-v0.9.1`:

```yaml
plugins:
  - releasekit:
      include_tags:
        - ^core-
```

An invalid expression stops the build with a message that names the option.

## In a marker

Every option on this page can also be set in a marker, which replaces the
plugin option for that marker only. That allows a short list on the home page
and the full history on the changelog page:

```markdown
<!-- releasekit limit=3 -->
```

```markdown
<!-- releasekit include-tags="^core-" exclude-tags="rc\d+$" since=v1.0.0 -->
```

A marker takes a single expression for `include-tags` and `exclude-tags`, and
it replaces the whole list from `mkdocs.yml`. Quote values that contain spaces
or characters such as `|` and `$`.

## What the selection changes

- **Latest, breaking changes and folding.** The latest release, the breaking
  changes block and `collapse_notes` all work on the releases that are shown.
  With `until: v2.0.0`, the "Latest" badge goes to the newest stable release in
  that range.
- **Compare links.** A release is compared with the one before it in the
  changelog, so a release at the edge of `limit` still links to its real
  predecessor, even though that release is not shown. Releases removed by
  `include_tags` or `exclude_tags` are skipped.
- **Performance.** Only the releases that are shown are rendered by GitHub. A
  small `limit` makes the build do less work.
- **Nothing left.** When the options leave no release, the page says "No
  releases match the configured filters."
