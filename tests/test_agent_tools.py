import pytest
from debug_assistant import agent as ag


class FakeState(dict):
    pass


class FakeToolContext:
    def __init__(self): self.state = FakeState()


@pytest.fixture(autouse=True)
def fake_registry(monkeypatch):
    class FakeReg:
        def __init__(self): self.selected = []
        def is_selected(self, fn): return fn in self.selected
        async def select(self, fn): self.selected.append(fn); return "/tmp/x"
        async def ask(self, fn, q): return "Look at auth.py:42 — token not revalidated."
    reg = FakeReg()
    monkeypatch.setattr(ag, "registry", reg)
    from debug_assistant.github_repos import RepoSummary, RepoDetail
    monkeypatch.setattr(ag.github_repos, "list_repositories",
        lambda token, query=None: [RepoSummary("me/alpha","alpha","A","Python",5,"main","",False)])
    monkeypatch.setattr(ag.github_repos, "get_repository",
        lambda fn, token: RepoDetail("me/alpha","alpha","A","Python",9,"main","",False,
                                     "https://github.com/me/alpha"))
    monkeypatch.setattr(ag, "GITHUB_TOKEN", "tok")
    return reg


async def test_list_my_repositories_emits_picker():
    ctx = FakeToolContext()
    out = await ag.list_my_repositories(tool_context=ctx)
    assert "me/alpha" in out
    surfaces = ctx.state["surfaces"]
    assert surfaces[-1]["kind"] == "picker"


async def test_select_repository_emits_overview_and_sets_active(fake_registry):
    ctx = FakeToolContext()
    out = await ag.select_repository("me/alpha", tool_context=ctx)
    assert "me/alpha" in out
    assert "me/alpha" in fake_registry.selected
    kinds = [s["kind"] for s in ctx.state["surfaces"]]
    assert "overview" in kinds
    assert ctx.state["active_repo"] == "me/alpha"


async def test_ask_copilot_emits_code_card_and_chips():
    ctx = FakeToolContext()
    ctx.state["active_repo"] = "me/alpha"
    out = await ag.ask_copilot("why fail?", tool_context=ctx)
    assert "auth.py" in out
    kinds = [s["kind"] for s in ctx.state["surfaces"]]
    assert "code" in kinds and "chips" in kinds


async def test_ask_copilot_without_repo_emits_picker_again(fake_registry):
    ctx = FakeToolContext()
    out = await ag.ask_copilot("why fail?", tool_context=ctx)
    assert "pick a repository" in out.lower()
    assert ctx.state["surfaces"][-1]["kind"] == "picker"


async def test_list_my_repositories_surfaces_error_on_failure(monkeypatch):
    def boom(token, query=None):
        raise RuntimeError("Bad credentials")
    monkeypatch.setattr(ag.github_repos, "list_repositories", boom)
    ctx = FakeToolContext()
    out = await ag.list_my_repositories(tool_context=ctx)  # must NOT raise
    assert "failed" in out.lower()
    assert ctx.state["surfaces"][-1]["kind"] == "error"
