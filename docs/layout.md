# Changelog layout

Besides the release notes themselves, the plugin can show more about each
release, group releases by version, and gather breaking changes in one place.
Every feature on this page is **off by default**, so existing changelogs do not
change until you turn something on.

```yaml
plugins:
  - releasekit:
      badges: true
      show_author: true
      show_compare: true
      show_assets: true
      breaking_summary: true
      group_by: minor
      collapse_older: 2
      toc_depth: 4
```

These are plugin options only. Unlike `github` and `pypi`, they cannot be set
in a marker.

## Badges

With `badges: true`, a small label appears in front of the release date:

| Badge             | Shown when                                                         |
| ----------------- | ------------------------------------------------------------------ |
| **Latest**        | The newest release that is not a pre-release.                      |
| **Pre-release**   | The release is marked as a pre-release on GitHub.                  |
| **Breaking changes** | The release notes announce breaking changes (see below).        |

The badges are styled with a small stylesheet that the plugin adds to your site
by itself. It uses the colour variables of Material for MkDocs, with a dark
mode, and works with other themes too.

## Release details

| Option         | Adds to each release                                                  |
| -------------- | --------------------------------------------------------------------- |
| `show_author`  | `by @login`, linked to the profile of the person who published it.    |
| `show_compare` | A **Compare** link to the GitHub diff with the previous release.      |
| `show_assets`  | The files attached to the release, with their size and download count. |

The previous release is the next older one that is shown, so excluded
pre-releases are skipped. The oldest release has no compare link.

## Breaking changes summary

With `breaking_summary: true`, a block at the top of the changelog lists the
breaking changes of the current release, the newest one that is not a
pre-release, linked to its notes. Older releases are not included: they carry a
badge and keep their own notes. When the current release has no breaking
changes, no block is shown.

The block is collapsed, so it does not push the changelog down: it shows
"Breaking changes in 2.3.0" and opens on click. Material for MkDocs draws it
like a red collapsible admonition. The plugin recognises two conventions in release notes:

- A heading that contains the word "breaking", such as `## Breaking changes` or
  `### ⚠️ Breaking`. Every list item below it is collected, or the text when
  there is no list.
- A list item that starts with `BREAKING`, or that uses a
  [conventional commit](https://www.conventionalcommits.org/) marker such as
  `feat(api)!: remove the old endpoint`.

### Your own keywords

Notes that do not use the word "breaking" can still be recognised with
`breaking_keywords`, a list of regular expressions. They are searched, ignoring
case, in every heading and every list item, anywhere in the text:

```yaml
plugins:
  - releasekit:
      breaking_keywords:
        - \bremoved\b
        - \bdeprecat
        - "label: breaking-change"
```

A heading that matches collects the list items below it, as for "breaking". A
list item that matches is collected on its own. They add to the rules above and
do not replace them. Keywords also feed the badge and `r.breaking` in templates.

Be specific: a keyword such as `remove` also matches "removes a typo", and
unlike the heading rule above, custom keywords are not cancelled by a "no" or
"non" in front of them.

Text inside fenced code blocks is ignored, and so are tables. A horizontal rule
ends a heading's section. To stay short, the summary shows at most five items
per release and links to the release for the rest. The `md_in_html` Markdown
extension is switched on for you when this option is used.

## Grouping releases

`group_by` puts releases under a heading per version series:

- `minor`: `3.1.x`, `3.0.x`, `2.4.x`, ...
- `major`: `3.x`, `2.x`, ...
- `none` (default): a flat list.

Tags that do not contain a version number end up in "Other releases".

`heading_level` then applies to the group headings, and the releases sit one
level below.

### Collapsing older groups

Set `collapse_older` to the number of newest groups that should stay open.
The others are folded into a `<details>` element showing how many releases they
hold.

```yaml
group_by: minor
collapse_older: 2   # the two newest series are open, the rest are folded
```

A group that holds the latest release is never folded. `collapse_older: 0`
folds every other group. Leave it unset to show all groups open
and not collapsible. The `md_in_html` Markdown extension is switched on for you
when collapsing is used.

## Collapsing release notes

With `collapse_notes: true`, the notes of every release are folded except those
of the latest one (the newest release that is not a pre-release). The heading,
the badges and the line with the date and links stay visible, and a
"Release notes" toggle opens the rest, including the assets.

```yaml
group_by: minor
collapse_older: 1
collapse_notes: true
```

Together with `collapse_older`, this gives a page where only the latest release
is fully open, and everything else is one click away. The `md_in_html` Markdown
extension is switched on for you. A [custom template](#custom-release-template)
lays out the release itself, so it is not folded.

## Table of contents

Release notes written by GitHub's renderer are raw HTML, which the `toc`
extension of MkDocs does not look at, so only release headings reach the table
of contents of the page. `toc_depth` adds the headings inside the notes
("Features", "Bug fixes", ...) up to the given level (1 to 6):

| Value | Table of contents                                            |
| ----- | ------------------------------------------------------------ |
| `0`   | Default. Release notes stay out of it.                       |
| `4`   | With `group_by`, groups (2), releases (3) and sections (4).  |

The level is the HTML heading level, so count one more when releases are
grouped. With `markdown_renderer: local`, the `toc` extension already handles
the headings of the notes.

## Custom release template

For full control over the layout of a release, point `template` at a
[Jinja2](https://jinja.palletsprojects.com/) file, relative to `mkdocs.yml`:

```yaml
plugins:
  - releasekit:
      template: docs/release.md.j2
```

The template is rendered once per release and must produce Markdown. It
replaces the default layout, so the badge, author, compare and asset options
do not apply to it; use the variables below instead. Grouping, the summary and
`toc_depth` still work.

```jinja
<a id="{{ r.anchor }}"></a>

{{ r.heading }} {{ r.title }}{{ " (latest)" if r.is_latest }}

Released {{ r.date.strftime("%d %B %Y") }}{{ " by " ~ r.author if r.author }}.
{% if r.compare_url %}[What changed]({{ r.compare_url }}){% endif %}

{% for a in r.assets %}
- [{{ a.name }}]({{ a.url }}) ({{ a.size | human_size }})
{% endfor %}

{{ r.body }}
```

The release is available as `r` (and as `release`):

| Variable                       | Meaning                                                    |
| ------------------------------ | ---------------------------------------------------------- |
| `tag`, `version`, `title`      | The tag, the tag without a leading `v`, and the title.     |
| `date`                         | A `datetime.date`.                                         |
| `url`, `pypi_url`              | GitHub release page, and the PyPI page when configured.    |
| `compare_url`                  | GitHub comparison with the previous release, or none.      |
| `author`, `author_url`         | Login and profile URL of the publisher, or none.           |
| `assets`                       | Items with `name`, `url`, `size` and `download_count`.     |
| `is_latest`, `is_prerelease`   | Booleans.                                                  |
| `breaking`                     | A list of breaking change snippets (Markdown).             |
| `heading`                      | The `#` characters for the heading of this release.        |
| `anchor`                       | The id to link to, as used by the breaking changes summary. |
| `body`, `body_is_html`         | The release notes, and whether they are already HTML.      |

The `human_size` filter turns a number of bytes into text such as `82.0 KB`.
Referring to an unknown variable is an error, so typos fail the build instead
of producing empty output.
