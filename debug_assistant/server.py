"""Web UI backend for the debugging-assistant agent.

A small FastAPI server that wraps the SAME ADK ``root_agent`` and persistent
``copilot_backend`` used by the terminal CLI (``debug_assistant/agent.py``) and
exposes them to a browser chat UI.

Endpoints
---------
* ``GET  /``            -> the chat page (static/index.html)
* ``GET  /api/health``  -> backend readiness + which env vars are set
* ``POST /api/chat``    -> run one agent turn; returns the final answer plus the
                           tool calls the agent made (so the UI can show when it
                           decided to call ``ask_copilot``).

This talks to the REAL backend: it needs ``GOOGLE_API_KEY`` (for the Gemini ADK
agent) and GitHub Copilot access (for the tool). If those are missing or the
Copilot session fails to start, the error is returned as a normal chat reply
with ``error: true`` so the UI can surface it instead of the server 500-ing.

Run:
    pip install -r requirements.txt        # includes fastapi + uvicorn
    python -m debug_assistant.server       # serves http://127.0.0.1:8000
"""

from __future__ import annotations

import os
import traceback
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# Reuse the exact agent + persistent Copilot backend from the CLI. Importing the
# module runs its load_dotenv(), so .env is already applied.
from debug_assistant.agent import (
    ADK_MODEL,
    TARGET_REPO_PATH,
    copilot_backend,
    root_agent,
)
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

APP_NAME = "debug_assistant"
USER_ID = "web-user"

STATIC_DIR = Path(__file__).parent / "static"

# One ADK session service for the process; one ADK session per browser tab
# (keyed by the session_id the client generates). The Copilot-side context lives
# in the single shared persistent copilot_backend session.
session_service = InMemorySessionService()
_known_sessions: set[str] = set()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # We intentionally do NOT start the Copilot backend here — starting it lazily
    # on the first message lets the server boot (and serve the UI) even before
    # credentials are configured, and surfaces auth errors in the chat instead.
    yield
    # Clean shutdown of the persistent Copilot client/session.
    try:
        await copilot_backend.stop()
    except Exception:
        pass


app = FastAPI(title="Debugging Assistant", lifespan=lifespan)


class ChatRequest(BaseModel):
    session_id: str
    message: str


class ToolCall(BaseModel):
    name: str
    args: dict | None = None
    response: str | None = None


class ChatResponse(BaseModel):
    reply: str
    tool_calls: list[ToolCall] = []
    error: bool = False


async def _ensure_session(session_id: str) -> None:
    if session_id in _known_sessions:
        return
    await session_service.create_session(
        app_name=APP_NAME, user_id=USER_ID, session_id=session_id
    )
    _known_sessions.add(session_id)


@app.get("/api/health")
async def health() -> JSONResponse:
    return JSONResponse(
        {
            "ok": True,
            "adk_model": ADK_MODEL,
            "target_repo_path": TARGET_REPO_PATH,
            "target_repo_exists": os.path.isdir(TARGET_REPO_PATH),
            "google_api_key_set": bool(os.environ.get("GOOGLE_API_KEY")),
            "copilot_token_set": bool(
                os.environ.get("COPILOT_GITHUB_TOKEN")
                or os.environ.get("GH_TOKEN")
                or os.environ.get("GITHUB_TOKEN")
            ),
        }
    )


@app.post("/api/chat", response_model=ChatResponse)
async def chat(req: ChatRequest) -> ChatResponse:
    message = req.message.strip()
    if not message:
        return ChatResponse(reply="(empty message)", error=True)

    try:
        await _ensure_session(req.session_id)

        runner = Runner(
            agent=root_agent, app_name=APP_NAME, session_service=session_service
        )
        content = types.Content(role="user", parts=[types.Part(text=message)])

        final_text = ""
        tool_calls: list[ToolCall] = []
        pending: dict[str, ToolCall] = {}

        async for event in runner.run_async(
            user_id=USER_ID, session_id=req.session_id, new_message=content
        ):
            if not (event.content and event.content.parts):
                continue
            for part in event.content.parts:
                # Capture the agent's decision to call a tool, and its result, so
                # the UI can show the ask_copilot round-trip while testing.
                fc = getattr(part, "function_call", None)
                if fc is not None:
                    tc = ToolCall(name=fc.name, args=dict(fc.args or {}))
                    pending[fc.name] = tc
                    tool_calls.append(tc)
                fr = getattr(part, "function_response", None)
                if fr is not None and fr.name in pending:
                    resp = fr.response
                    if isinstance(resp, dict):
                        resp = resp.get("result", resp)
                    pending[fr.name].response = str(resp)

            if event.is_final_response() and event.content.parts:
                text = event.content.parts[0].text
                if text:
                    final_text = text

        return ChatResponse(
            reply=final_text or "(no final response)", tool_calls=tool_calls
        )

    except Exception as exc:  # surface real backend errors in-chat, don't 500
        detail = f"{type(exc).__name__}: {exc}"
        traceback.print_exc()
        return ChatResponse(
            reply=(
                "Backend error while running the agent:\n\n"
                f"{detail}\n\n"
                "Check that GOOGLE_API_KEY is set, GitHub Copilot auth is "
                "configured, and TARGET_REPO_PATH points at a local clone "
                "(see /api/health)."
            ),
            error=True,
        )


# Serve the chat page at "/" and any other static assets under /static.
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"))


def main() -> None:
    import uvicorn

    host = os.environ.get("WEB_HOST", "127.0.0.1")
    port = int(os.environ.get("WEB_PORT", "8000"))
    print(f"Debugging-assistant web UI -> http://{host}:{port}")
    print(f"Target repo: {TARGET_REPO_PATH}  |  ADK model: {ADK_MODEL}")
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()
