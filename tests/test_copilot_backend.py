import asyncio
import pytest
from debug_assistant import copilot_backend as cb


class FakeSession:
    def __init__(self): self.sent = []
    async def send_and_wait(self, prompt):
        self.sent.append(prompt)
        class R:  # mimic AssistantMessageData-bearing reply
            data = type("D", (), {"content": f"answer to: {prompt}"})()
        return R()
    async def disconnect(self): pass


class FakeClient:
    def __init__(self, config, auto_start=False): self.config = config; self.stopped = False
    async def start(self): pass
    async def create_session(self, **kw): return FakeSession()
    async def stop(self): self.stopped = True


@pytest.fixture
def registry(tmp_path, monkeypatch):
    clones = []
    def fake_clone(full_name, dest, token):
        clones.append((full_name, dest))
        return dest
    monkeypatch.setattr(cb, "CopilotClient", FakeClient)
    reg = cb.RepoRegistry(token="tok", clone_root=str(tmp_path), clone_fn=fake_clone)
    reg._clones = clones
    return reg


async def test_select_then_ask(registry):
    await registry.select("me/alpha")
    out = await registry.ask("me/alpha", "why does it crash?")
    assert out == "answer to: why does it crash?"


async def test_select_is_cached(registry):
    await registry.select("me/alpha")
    await registry.select("me/alpha")
    assert len(registry._clones) == 1  # cloned once


async def test_ask_unknown_repo_raises(registry):
    with pytest.raises(cb.RepoNotSelectedError):
        await registry.ask("me/never", "q")
