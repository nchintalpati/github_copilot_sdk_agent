import json
import httpx
import pytest
from debug_assistant import github_repos as gr


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler), base_url=gr.GITHUB_API)


def test_list_repositories_maps_and_filters():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/user/repos"
        assert request.headers["Authorization"] == "Bearer tok"
        body = [
            {"full_name": "me/alpha", "name": "alpha", "description": "A",
             "language": "Python", "stargazers_count": 5, "default_branch": "main",
             "pushed_at": "2026-05-01T00:00:00Z", "private": False},
            {"full_name": "me/beta", "name": "beta", "description": None,
             "language": None, "stargazers_count": 0, "default_branch": "main",
             "pushed_at": "2026-04-01T00:00:00Z", "private": True},
        ]
        return httpx.Response(200, json=body)

    repos = gr.list_repositories(token="tok", query="alp", client=_client(handler))
    assert [r.full_name for r in repos] == ["me/alpha"]
    assert repos[0].language == "Python"
    assert repos[0].stars == 5


def test_get_repository_builds_detail():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/repos/me/alpha"
        return httpx.Response(200, json={
            "full_name": "me/alpha", "name": "alpha", "description": "A repo",
            "language": "Python", "stargazers_count": 9, "default_branch": "main",
            "pushed_at": "2026-05-01T00:00:00Z", "private": False,
            "html_url": "https://github.com/me/alpha"})

    detail = gr.get_repository("me/alpha", token="tok", client=_client(handler))
    assert detail.full_name == "me/alpha"
    assert detail.stars == 9
    assert detail.html_url.endswith("/me/alpha")


def test_list_repositories_raises_on_401():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"message": "Bad credentials"})
    with pytest.raises(gr.GitHubError):
        gr.list_repositories(token="bad", client=_client(handler))
