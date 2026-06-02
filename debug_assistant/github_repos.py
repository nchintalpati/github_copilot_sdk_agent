"""Minimal GitHub REST client: list the authenticated user's repos + repo metadata.

Pure data in/out (no ADK/A2UI deps). A caller may inject a pre-built httpx.Client
(used by tests via MockTransport); otherwise one is created per call.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import httpx

GITHUB_API = "https://api.github.com"


class GitHubError(RuntimeError):
    """Raised when the GitHub API returns a non-2xx response."""


@dataclass
class RepoSummary:
    full_name: str
    name: str
    description: str
    language: str
    stars: int
    default_branch: str
    pushed_at: str
    private: bool


@dataclass
class RepoDetail(RepoSummary):
    html_url: str


def _headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def _new_client() -> httpx.Client:
    return httpx.Client(base_url=GITHUB_API, timeout=20.0)


def _check(resp: httpx.Response) -> None:
    if resp.status_code // 100 != 2:
        msg = resp.json().get("message", resp.text) if resp.content else resp.text
        raise GitHubError(f"GitHub API {resp.status_code}: {msg}")


def list_repositories(
    token: str,
    query: Optional[str] = None,
    client: Optional[httpx.Client] = None,
) -> list[RepoSummary]:
    """List the token owner's repos (most-recently-pushed first), optionally
    filtered by a case-insensitive substring of the name."""
    owns = client or _new_client()
    try:
        resp = owns.get(
            "/user/repos",
            headers=_headers(token),
            params={"per_page": 100, "sort": "pushed", "affiliation": "owner"},
        )
        _check(resp)
        repos = [
            RepoSummary(
                full_name=r["full_name"],
                name=r["name"],
                description=r.get("description") or "",
                language=r.get("language") or "",
                stars=r.get("stargazers_count", 0),
                default_branch=r.get("default_branch") or "main",
                pushed_at=r.get("pushed_at") or "",
                private=bool(r.get("private")),
            )
            for r in resp.json()
        ]
    finally:
        if client is None:
            owns.close()
    if query:
        q = query.lower()
        repos = [r for r in repos if q in r.name.lower()]
    return repos


def get_repository(
    full_name: str,
    token: str,
    client: Optional[httpx.Client] = None,
) -> RepoDetail:
    """Fetch one repo's metadata (owner/name)."""
    owns = client or _new_client()
    try:
        resp = owns.get(f"/repos/{full_name}", headers=_headers(token))
        _check(resp)
        r = resp.json()
    finally:
        if client is None:
            owns.close()
    return RepoDetail(
        full_name=r["full_name"],
        name=r["name"],
        description=r.get("description") or "",
        language=r.get("language") or "",
        stars=r.get("stargazers_count", 0),
        default_branch=r.get("default_branch") or "main",
        pushed_at=r.get("pushed_at") or "",
        private=bool(r.get("private")),
        html_url=r.get("html_url") or f"https://github.com/{full_name}",
    )
