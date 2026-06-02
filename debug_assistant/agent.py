"""The ADK debugging-assistant agent and its single Copilot-backed tool.

Architecture
------------
A Google ADK ``LlmAgent`` (a Gemini model by default) receives natural-language
questions. It is given exactly one custom function tool, ``ask_copilot``, which
forwards a question to the GitHub Copilot SDK. A single ``CopilotClient`` plus
one persistent ``Session`` are created once and reused across calls; Copilot
operates inside a local clone of the target repository and returns its answer.

API verification (CRITICAL)
---------------------------
Both SDKs are evolving/preview, so every SDK call below was checked against
current docs rather than memory:

* github-copilot-sdk == 0.3.0  (import package: ``copilot``)
  - python/README.md + python/copilot/{client,session}.py and
    python/copilot/generated/session_events.py at the v0.3.0 tag
* google-adk == 2.1.0
  - https://adk.dev (Agents / Tools / Runtime) and github.com/google/adk-python

Every SDK symbol below was checked against the v0.3.0 *tagged* source (not the
moving ``main`` branch), because the version is pinned. No method names were
invented; see ACCURACY_REPORT.md for the full audit.
"""

from __future__ import annotations

import asyncio
import os

from dotenv import load_dotenv

# GitHub Copilot SDK. Distributed on PyPI as ``github-copilot-sdk`` but imported
# as ``copilot``. Import paths verified against the v0.3.0 tagged source
# (python/README.md, python/copilot/__init__.py, and
# python/copilot/generated/session_events.py). NOTE: AssistantMessageData lives
# under ``copilot.generated.session_events`` in 0.3.0 (there is no top-level
# ``copilot.session_events`` module).
from copilot import CopilotClient, SubprocessConfig
from copilot.session import PermissionHandler
from copilot.generated.session_events import AssistantMessageData

# Google ADK. ``LlmAgent`` lives in ``google.adk.agents`` (verified: adk.dev /
# google-adk examples).
from google.adk.agents import LlmAgent

# Load .env so model auth (GOOGLE_API_KEY) and the settings below are available
# whether this module is run via main.py or imported by `adk run` / `adk web`.
load_dotenv()


# ---------------------------------------------------------------------------
# Configuration (all overridable via environment / .env)
# ---------------------------------------------------------------------------

# ADK agent model. Any Gemini model id works; default is a current Gemini model.
ADK_MODEL = os.environ.get("ADK_MODEL", "gemini-2.5-flash")

# Absolute path to the LOCAL CLONE the Copilot CLI should operate in. Copilot
# reads and searches files relative to this directory.
TARGET_REPO_PATH = os.environ.get("TARGET_REPO_PATH", os.getcwd())

# Optional Copilot model (e.g. "gpt-5", "gpt-4.1", "claude-sonnet-4.5"). When
# unset we omit it so the Copilot CLI chooses its own default model.
COPILOT_MODEL = os.environ.get("COPILOT_MODEL") or None

# Explicit Copilot GitHub token. When unset, the SDK auto-detects (in priority
# order) COPILOT_GITHUB_TOKEN -> GH_TOKEN -> GITHUB_TOKEN, or falls back to the
# signed-in `copilot` CLI user. Verified: docs/auth/authenticate.md.
COPILOT_GITHUB_TOKEN = os.environ.get("COPILOT_GITHUB_TOKEN") or None


class CopilotBackend:
    """Owns one ``CopilotClient`` and one persistent ``Session``, reused for every
    ``ask_copilot`` call (the "persistent Session" required by the spec)."""

    def __init__(
        self,
        repo_path: str,
        model: str | None = None,
        github_token: str | None = None,
    ) -> None:
        self._repo_path = repo_path
        self._model = model
        self._github_token = github_token
        self._client: CopilotClient | None = None
        # The Session object's concrete type is internal to the SDK; we only call
        # documented methods on it (send_and_wait / disconnect).
        self._session = None
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        """Spawn the (bundled) Copilot CLI and open one persistent session."""
        if self._client is not None:
            return

        # In github-copilot-sdk 0.3.0, CopilotClient takes a single positional
        # ``config`` object (SubprocessConfig) — NOT working_directory/github_token
        # keyword arguments. ``cwd`` makes the bundled CLI operate inside the local
        # repo clone; ``github_token`` (when provided, else None) takes priority
        # over env/keychain auth. ``auto_start=False`` preserves the explicit
        # start()/stop() lifecycle below (the default is True). Verified against
        # the v0.3.0 tagged python/copilot/client.py and python/README.md.
        config = SubprocessConfig(cwd=self._repo_path, github_token=self._github_token)
        self._client = CopilotClient(config, auto_start=False)
        await self._client.start()

        # create_session: ``on_permission_request=PermissionHandler.approve_all``
        # auto-approves Copilot's built-in tools (read_file, grep, shell, ...) so
        # it can inspect the repo without blocking on interactive prompts.
        # ``model`` is optional unless using a custom (BYOK) provider.
        # Verified against the v0.3.0 create_session signature in
        # python/copilot/client.py (on_permission_request is keyword-only;
        # model/working_directory/github_token are also accepted kwargs there).
        session_kwargs: dict[str, object] = {
            "on_permission_request": PermissionHandler.approve_all
        }
        if self._model:
            session_kwargs["model"] = self._model

        self._session = await self._client.create_session(**session_kwargs)

    async def ask(self, question: str) -> str:
        """Send one question to the persistent session and return Copilot's text."""
        await self.start()

        # One in-flight turn at a time on the shared persistent session.
        async with self._lock:
            # send_and_wait: send a prompt and await the final assistant reply.
            # Verified against v0.3.0 python/copilot/session.py:
            #   async def send_and_wait(self, prompt, *, ...) -> SessionEvent | None
            reply = await self._session.send_and_wait(question)

        if reply is None:
            return "Copilot returned no response."

        # reply.data is a tagged union of session-event payloads; the final answer
        # is an AssistantMessageData whose ``.content`` holds the text. This match
        # mirrors python/samples/chat.py exactly.
        match reply.data:
            case AssistantMessageData() as data:
                return data.content

        # Fallback for any non-message final payload (rare): surface something
        # readable rather than guessing at an undocumented shape.
        return str(getattr(reply.data, "content", reply.data))

    async def stop(self) -> None:
        """Tear down the session and client. Verified: python/README.md
        "Manual Resource Management" (session.disconnect(), client.stop())."""
        if self._session is not None:
            await self._session.disconnect()
            self._session = None
        if self._client is not None:
            await self._client.stop()
            self._client = None


# Single shared backend instance — this is the persistent CopilotClient + Session
# that the tool reuses across questions.
copilot_backend = CopilotBackend(
    repo_path=TARGET_REPO_PATH,
    model=COPILOT_MODEL,
    github_token=COPILOT_GITHUB_TOKEN,
)


async def ask_copilot(question: str) -> str:
    """Ask GitHub Copilot a question about the target repository.

    Use this for ANY question about the target Git repository's code: how
    something works, where a symbol is defined, why an error occurs, how to fix
    a bug, or what a file or function does. Copilot inspects the local clone and
    returns its analysis.

    Args:
        question: A clear, self-contained natural-language question about the
            target repository.

    Returns:
        Copilot's answer as plain text.
    """
    # ADK derives this tool's JSON schema from the type hints and docstring above.
    return await copilot_backend.ask(question)


def build_agent() -> LlmAgent:
    """Construct the ADK debugging-assistant agent."""
    return LlmAgent(
        model=ADK_MODEL,
        name="debug_assistant",
        description="Answers debugging questions about a target GitHub repository.",
        instruction=(
            "You are a debugging assistant for one specific GitHub repository. "
            "For any question about that repository's code, behavior, errors, or "
            "structure, call the `ask_copilot` tool with a clear, self-contained "
            "question, then base your answer on its response. Do not guess about "
            "repository contents you have not retrieved through the tool. Relay "
            "Copilot's findings concisely and mention the file or symbol names it "
            "reports."
        ),
        # ADK auto-wraps a plain Python function as a FunctionTool from its type
        # hints + docstring; async tool functions are awaited. Verified: adk.dev
        # "Function tools" ("Provide the function directly").
        tools=[ask_copilot],
    )


# ADK convention: expose ``root_agent`` so the same agent can also be launched
# with `adk run` / `adk web`. main.py imports this for the terminal loop.
root_agent = build_agent()
