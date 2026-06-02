from debug_assistant import a2ui_surfaces as s
from debug_assistant.github_repos import RepoSummary, RepoDetail


def _valid(surface: dict) -> None:
    assert set(surface) >= {"id", "kind", "a2ui"}
    s.validate(surface["a2ui"])  # raises ValueError if invalid


def test_repo_picker_valid_and_has_actions():
    repos = [
        RepoSummary("me/alpha", "alpha", "A", "Python", 5, "main", "2026-05-01T00:00:00Z", False),
        RepoSummary("me/beta", "beta", "", "", 0, "main", "2026-04-01T00:00:00Z", True),
    ]
    surf = s.repo_picker(repos, seq=1)
    assert surf["kind"] == "picker"
    _valid(surf)
    blob = str(surf["a2ui"])
    assert "me/alpha" in blob and "Select repository" in blob


def test_repo_overview_valid():
    d = RepoDetail("me/alpha", "alpha", "A repo", "Python", 9, "main",
                   "2026-05-01T00:00:00Z", False, "https://github.com/me/alpha")
    surf = s.repo_overview(d, seq=2)
    assert surf["kind"] == "overview"
    _valid(surf)


def test_code_card_valid():
    surf = s.code_card("auth.py", "40-44", "if not token:\n    return None", seq=3)
    assert surf["kind"] == "code"
    _valid(surf)


def test_follow_up_chips_valid_and_prompts():
    surf = s.follow_up_chips(["What refreshes it?", "Show the fix"], seq=4)
    assert surf["kind"] == "chips"
    _valid(surf)
    assert "Show the fix" in str(surf["a2ui"])


def test_error_surface_valid():
    surf = s.error_surface("Clone failed: nope", seq=5)
    assert surf["kind"] == "error"
    _valid(surf)
