"""Multi-repo GitHub Copilot backend: clone-on-demand + per-repo persistent session.

Generalizes the original single-repo CopilotBackend. Each selected repo gets one
shallow clone (cached) and one persistent Copilot Session, reused across questions.
The Copilot SDK calls match the verified v0.3.0 shapes used in the original agent.py.
"""
from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from typing import Callable, Optional

from copilot import CopilotClient, SubprocessConfig
from copilot.session import PermissionHandler
from copilot.generated.session_events import AssistantMessageData


class RepoNotSelectedError(RuntimeError):
    """Raised when asking about a repo that has not been selected/cloned."""


def default_clone(full_name: str, dest: str, token: Optional[str]) -> str:
    """Shallow-clone ``owner/name`` into ``dest``. Token (if any) is used inline."""
    auth = f"x-access-token:{token}@" if token else ""
    url = f"https://{auth}github.com/{full_name}.git"
    subprocess.run(
        ["git", "clone", "--depth", "1", url, dest],
        check=True, capture_output=True, text=True,
    )
    return dest


@dataclass
class _Repo:
    full_name: str
    clone_path: str
    client: object
    session: object
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class RepoRegistry:
    def __init__(
        self,
        token: Optional[str],
        clone_root: Optional[str] = None,
        model: Optional[str] = None,
        clone_fn: Callable[[str, str, Optional[str]], str] = default_clone,
        copilot_token: Optional[str] = None,
    ) -> None:
        # `token` authenticates the GitHub REST API + git clone (any repo-read
        # token, including a fine-grained PAT). `copilot_token` authenticates the
        # Copilot session: when None, the Copilot SDK uses the signed-in `copilot`
        # CLI login (PATs are NOT accepted by the Copilot service, so we never
        # forward the REST token here).
        self._token = token
        self._copilot_token = copilot_token
        self._model = model
        self._clone_fn = clone_fn
        self._clone_root = clone_root or tempfile.mkdtemp(prefix="repochat-")
        self._repos: dict[str, _Repo] = {}
        self._select_lock = asyncio.Lock()

    def is_selected(self, full_name: str) -> bool:
        return full_name in self._repos

    async def select(self, full_name: str) -> str:
        """Clone (if new) and open a persistent Copilot session. Idempotent."""
        async with self._select_lock:
            if full_name in self._repos:
                return self._repos[full_name].clone_path
            dest = os.path.join(self._clone_root, full_name.replace("/", "__"))
            if not os.path.isdir(dest):
                self._clone_fn(full_name, dest, self._token)
            config = SubprocessConfig(cwd=dest, github_token=self._copilot_token)
            client = CopilotClient(config, auto_start=False)
            await client.start()
            kwargs: dict[str, object] = {"on_permission_request": PermissionHandler.approve_all}
            if self._model:
                kwargs["model"] = self._model
            session = await client.create_session(**kwargs)
            self._repos[full_name] = _Repo(full_name, dest, client, session)
            return dest

    async def ask(self, full_name: str, question: str) -> str:
        repo = self._repos.get(full_name)
        if repo is None:
            raise RepoNotSelectedError(f"{full_name} has not been selected yet.")
        async with repo.lock:
            reply = await repo.session.send_and_wait(question)
        if reply is None:
            return "Copilot returned no response."
        match reply.data:
            case AssistantMessageData() as data:
                return data.content
        return str(getattr(reply.data, "content", reply.data))

    async def stop_all(self) -> None:
        for repo in self._repos.values():
            try:
                await repo.session.disconnect()
            except Exception:
                pass
            try:
                await repo.client.stop()
            except Exception:
                pass
        self._repos.clear()
        shutil.rmtree(self._clone_root, ignore_errors=True)
