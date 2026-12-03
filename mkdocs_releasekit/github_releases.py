from __future__ import annotations

import dataclasses
import datetime
from collections.abc import Callable, Sequence

import httpx
from tenacity import (
    Retrying,
    nap,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from . import exceptions, urls


class GitHubRateLimitError(Exception):
    """Raised internally to trigger retry logic on HTTP 429."""


@dataclasses.dataclass
class Asset:
    """A file attached to a release."""

    name: str
    url: str
    size: int = 0
    download_count: int = 0

    @classmethod
    def from_rest(cls, data: dict) -> Asset:
        return cls(
            name=data["name"],
            url=data["browser_download_url"],
            size=int(data.get("size") or 0),
            download_count=int(data.get("download_count") or 0),
        )


@dataclasses.dataclass
class Release:
    name: str | None
    description: str | None
    url: str
    tag_name: str
    published_at: datetime.date
    is_draft: bool
    is_prerelease: bool
    author: str | None = None
    author_url: str | None = None
    assets: list[Asset] = dataclasses.field(default_factory=list)

    @classmethod
    def from_rest(cls, data: dict) -> Release:
        published_or_created = data.get("published_at") or data.get("created_at")
        if not published_or_created:
            raise exceptions.GitHubAPIError(
                f"GitHub API error release has no publication date:\n{data!r}"
            )
        author = data.get("author") or {}
        return cls(
            name=data["name"],
            description=data["body"],
            url=data["html_url"],
            tag_name=data["tag_name"],
            published_at=datetime.date.fromisoformat(published_or_created[:10]),
            is_draft=data["draft"],
            is_prerelease=data["prerelease"],
            author=author.get("login"),
            author_url=author.get("html_url"),
            assets=[Asset.from_rest(a) for a in data.get("assets") or []],
        )


def extract_releases(
    github_params: urls.GitHubParams,
    token: str | None,
    retries: int,
) -> Sequence[Release]:
    page = 1
    releases: list[Release] = []
    while True:
        result = github_call(
            url=github_params.releases_api_url,
            token=token,
            params={"per_page": 100, "page": page},
            retries=retries,
        )
        if not result:
            break
        try:
            releases.extend(Release.from_rest(r) for r in result)
        except (KeyError, TypeError) as exc:
            raise exceptions.GitHubAPIError(
                f"GitHub API error unexpected format:\n{result!r}"
            ) from exc
        page += 1

    # Sort by publication date descending
    return sorted(
        releases,
        key=lambda r: r.published_at,
        reverse=True,
    )


def github_call(
    url: str,
    token: str | None,
    params: dict[str, int],
    retries: int,
    sleep: Callable[[float], None] = nap.sleep,
) -> list[dict]:
    headers = {
        "Accept": "application/vnd.github+json",
    }
    if token:
        headers["Authorization"] = f"token {token}"

    response: httpx.Response | None = None
    total_attempts = max(1, retries + 1)
    try:
        for attempt in Retrying(
            stop=stop_after_attempt(total_attempts),
            retry=retry_if_exception_type(GitHubRateLimitError),
            wait=wait_exponential(multiplier=5, min=5),
            sleep=sleep,
            reraise=True,
        ):
            with attempt:
                try:
                    response = httpx.get(
                        url,
                        params=params,
                        headers=headers,
                    ).raise_for_status()
                except httpx.HTTPStatusError as exc:
                    if exc.response.status_code == 429:
                        raise GitHubRateLimitError(exc.response.text) from exc
                    raise

    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 401:
            raise exceptions.GitHubAPIError(
                "GitHub API authentication failed (401 Unauthorized)."
            ) from exc
        raise exceptions.GitHubAPIError(
            f"Unexpected GitHub API error status code: {exc.response.status_code}\n"
            f"{exc.response.text}"
        ) from exc
    except GitHubRateLimitError as exc:
        raise exceptions.GitHubAPIError(
            f"GitHub API rate limited (429) after {retries} retries."
        ) from exc
    except httpx.HTTPError as exc:
        raise exceptions.GitHubAPIError(
            "Could not retrieve changelog from github: " + str(exc)
        ) from exc

    if response is None:
        raise NotImplementedError("Unreachable: retry loop completed without response")

    response_payload = response.json()
    if not isinstance(response_payload, list):
        raise exceptions.GitHubAPIError(
            f"GitHub API error unexpected format:\n{response_payload!r}"
        )
    return response_payload


def render_markdown(
    github_params: urls.GitHubParams,
    text: str,
    token: str | None,
) -> str:
    """Render GFM to HTML using GitHub's own renderer (POST /markdown).

    The repository is passed as context so that ``#123`` references,
    ``@mentions`` and commit SHAs resolve against it.
    """
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"token {token}"
    try:
        response = httpx.post(
            f"{github_params.rest_api_url}/markdown",
            json={
                "text": text,
                "mode": "gfm",
                "context": f"{github_params.owner}/{github_params.repo}",
            },
            headers=headers,
            timeout=30,
        ).raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise exceptions.GitHubAPIError(
            "GitHub markdown rendering failed with status code "
            f"{exc.response.status_code}: {exc.response.text}"
        ) from exc
    except httpx.HTTPError as exc:
        raise exceptions.GitHubAPIError(
            "Could not render markdown with GitHub: " + str(exc)
        ) from exc
    return response.text
