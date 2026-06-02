"""RepoChat ADK 2.0 agent: pick a GitHub repo, then ask Copilot about it.

Showcases ADK 2.0: the plugin system (LatencyPlugin), tool callbacks
(before/after_tool_callback), session state, and streaming run_async (driven by
the server). Tools append validated A2UI v0.9 surfaces to session state; the
ag_ui_adk middleware streams them to the browser as AG-UI STATE_DELTA events.
"""
from __future__ import annotations

import os
import re
from typing import Any, Optional

from dotenv import load_dotenv

from google.adk.agents import LlmAgent
from google.adk.tools import BaseTool, ToolContext

from . import a2ui_surfaces, github_repos
from .copilot_backend import RepoRegistry, RepoNotSelectedError

load_dotenv()

ADK_MODEL = os.environ.get("ADK_MODEL", "gemini-2.5-flash")
COPILOT_MODEL = os.environ.get("COPILOT_MODEL") or None
GITHUB_TOKEN = (
    os.environ.get("COPILOT_GITHUB_TOKEN")
    or os.environ.get("GH_TOKEN")
    or os.environ.get("GITHUB_TOKEN")
)
# Copilot auth is SEPARATE from the GitHub REST/clone token above. The Copilot
# service does not accept fine-grained PATs, so we never forward GITHUB_TOKEN to
# it. By default the Copilot session uses your signed-in `copilot` CLI login
# (run the CLI and `/login` once). Set COPILOT_OAUTH_TOKEN only if you have a real
# Copilot OAuth token (e.g. for headless use).
COPILOT_OAUTH_TOKEN = os.environ.get("COPILOT_OAUTH_TOKEN") or None
CLONE_ROOT = os.environ.get("REPOCHAT_CLONE_ROOT") or None

# Single shared registry: clone-on-demand + per-repo persistent Copilot session.
registry = RepoRegistry(
    token=GITHUB_TOKEN,
    copilot_token=COPILOT_OAUTH_TOKEN,
    clone_root=CLONE_ROOT,
    model=COPILOT_MODEL,
)

# file:line citation, e.g. "auth.py:42" or "src/auth.py:40-44"
_CITATION = re.compile(r"([\w./-]+\.[A-Za-z0-9]+):(\d+(?:-\d+)?)")


def _emit(tool_context: ToolContext, surface: dict) -> None:
    """Append a surface to session state -> emitted as an AG-UI STATE_DELTA.

    The whole list is re-sent on each delta (ag_ui_adk emits add /surfaces with the
    full value); the frontend reconciles by surface id.
    """
    surfaces = list(tool_context.state.get("surfaces", []))
    surfaces.append(surface)
    tool_context.state["surfaces"] = surfaces


def _next_seq(tool_context: ToolContext) -> int:
    seq = int(tool_context.state.get("surface_seq", 0)) + 1
    tool_context.state["surface_seq"] = seq
    return seq


async def list_my_repositories(tool_context: ToolContext, query: str = "") -> str:
    """List the user's GitHub repositories and show a picker.

    Call this at the start of the conversation, or whenever the user wants to choose
    or switch repositories. Optionally filter by a name substring.

    Args:
        query: Optional case-insensitive substring to filter repo names.
    Returns:
        A short confirmation naming a few repos; the picker UI is shown to the user.
    """
    try:
        repos = github_repos.list_repositories(GITHUB_TOKEN, query or None)
    except Exception as exc:  # surface as an A2UI error instead of aborting the run
        _emit(tool_context, a2ui_surfaces.error_surface(
            f"Could not list your repositories: {exc}", _next_seq(tool_context)))
        return f"Failed to list repositories: {exc}"
    _emit(tool_context, a2ui_surfaces.repo_picker(repos, _next_seq(tool_context)))
    names = ", ".join(r.full_name for r in repos[:5]) or "(none found)"
    return f"Showed a picker with {len(repos)} repositories: {names}."


async def select_repository(full_name: str, tool_context: ToolContext) -> str:
    """Select and load a repository (clones it and prepares Copilot) so questions
    can be answered about it.

    Args:
        full_name: The repository in 'owner/name' form (e.g. 'me/alpha').
    Returns:
        A short confirmation; an overview card is shown to the user.
    """
    try:
        await registry.select(full_name)
        detail = github_repos.get_repository(full_name, GITHUB_TOKEN)
    except Exception as exc:  # surface as an A2UI error, keep prior context
        _emit(tool_context, a2ui_surfaces.error_surface(
            f"Could not load {full_name}: {exc}", _next_seq(tool_context)))
        return f"Failed to load {full_name}: {exc}"
    tool_context.state["active_repo"] = full_name
    _emit(tool_context, a2ui_surfaces.repo_overview(detail, _next_seq(tool_context)))
    return f"Loaded {full_name}. Ask me anything about its code."


async def ask_copilot(question: str, tool_context: ToolContext) -> str:
    """Ask GitHub Copilot a question about the currently selected repository.

    Use for any question about the selected repo's code, behavior, errors, or
    structure. Requires a repository to be selected first.

    Args:
        question: A clear, self-contained question about the selected repo.
    Returns:
        Copilot's answer; code citations and follow-up chips are shown to the user.
    """
    active = tool_context.state.get("active_repo")
    if not active:
        try:
            repos = github_repos.list_repositories(GITHUB_TOKEN)
            _emit(tool_context, a2ui_surfaces.repo_picker(repos, _next_seq(tool_context)))
        except Exception as exc:
            _emit(tool_context, a2ui_surfaces.error_surface(
                f"Could not list your repositories: {exc}", _next_seq(tool_context)))
        return "Please pick a repository first — I've shown the picker."
    try:
        answer = await registry.ask(active, question)
    except RepoNotSelectedError:
        return "That repository isn't loaded anymore — please pick one again."
    m = _CITATION.search(answer)
    if m:
        _emit(tool_context, a2ui_surfaces.code_card(
            m.group(1), m.group(2), _excerpt(answer, m), _next_seq(tool_context)))
    _emit(tool_context, a2ui_surfaces.follow_up_chips(
        _suggest_follow_ups(active), _next_seq(tool_context)))
    return answer


def _excerpt(answer: str, match: re.Match) -> str:
    """A short code-ish excerpt around the citation (best-effort, from the answer)."""
    return answer[match.start():match.start() + 240].strip()


def _suggest_follow_ups(repo: str) -> list[str]:
    return ["How is this tested?", "Where is the entry point?", "Show related files"]


def before_tool(tool: BaseTool, args: dict[str, Any], tool_context: ToolContext) -> Optional[dict]:
    """ADK 2.0 agent-level callback. Records the active tool in session state.

    (The web UI derives its "preparing…" indicator from AG-UI TOOL_CALL_START/END
    events; this callback demonstrates the ADK 2.0 callback + state hooks.)
    """
    tool_context.state["active_tool"] = tool.name
    return None


def after_tool(tool: BaseTool, args: dict[str, Any],
               tool_context: ToolContext, tool_response: dict) -> Optional[dict]:
    tool_context.state["active_tool"] = ""
    return None


def build_agent() -> LlmAgent:
    return LlmAgent(
        model=ADK_MODEL,
        name="repochat",
        description="Answers questions about a user-selected GitHub repository.",
        instruction=(
            "You are RepoChat. At the start of a conversation, call "
            "`list_my_repositories` so the user can pick a repository. When the user "
            "asks to select or switch a repo, call `select_repository` with its "
            "'owner/name'. For any question about the selected repository's code, "
            "behavior, errors, or structure, call `ask_copilot` and base your answer "
            "on its response, naming the files it cites. Keep replies concise. Do not "
            "guess about repository contents you have not retrieved via a tool."
        ),
        tools=[list_my_repositories, select_repository, ask_copilot],
        before_tool_callback=before_tool,
        after_tool_callback=after_tool,
    )


root_agent = build_agent()
