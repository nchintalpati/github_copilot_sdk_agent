"""RepoChat web backend: exposes the ADK 2.0 agent over AG-UI (SSE) and serves the
built React app.

The AG-UI middleware (ag_ui_adk) translates ADK events to AG-UI events, including
the STATE_DELTA events that carry our A2UI surfaces. The agent and Copilot backend
are the SAME ones used everywhere else.
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from google.adk.apps import App

from ag_ui_adk import ADKAgent, add_adk_fastapi_endpoint

from debug_assistant.agent import ADK_MODEL, root_agent, registry
from debug_assistant.observability import LatencyPlugin

APP_NAME = "repochat"
USER_ID = "web-user"
WEB_DIST = Path(__file__).parent.parent / "web" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await registry.stop_all()


app = FastAPI(title="RepoChat", lifespan=lifespan)

# --- Wrap the ADK agent for AG-UI. ---
# LatencyPlugin is registered the ADK 2.0 way: on an `App` (google.adk.apps.App),
# which accepts plugins=[...]. The ag_ui_adk middleware builds its Runner from this
# App via ADKAgent.from_app, so the plugin's before/after_tool_callback hooks run on
# every tool call the middleware drives. (ADKAgent.__init__ has no plugin hook.)
adk_app = App(name=APP_NAME, root_agent=root_agent, plugins=[LatencyPlugin()])
adk_agent = ADKAgent.from_app(
    adk_app,
    user_id=USER_ID,
    use_in_memory_services=True,
)
add_adk_fastapi_endpoint(app, adk_agent, path="/chat")


@app.get("/api/health")
async def health() -> JSONResponse:
    return JSONResponse({
        "ok": True,
        "adk_model": ADK_MODEL,
        "google_api_key_set": bool(os.environ.get("GOOGLE_API_KEY")),
        "github_token_set": bool(
            os.environ.get("COPILOT_GITHUB_TOKEN")
            or os.environ.get("GH_TOKEN")
            or os.environ.get("GITHUB_TOKEN")
        ),
    })


if WEB_DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=str(WEB_DIST / "assets")), name="assets")

    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(str(WEB_DIST / "index.html"))


def main() -> None:
    import uvicorn
    host = os.environ.get("WEB_HOST", "127.0.0.1")
    port = int(os.environ.get("WEB_PORT", "8000"))
    print(f"RepoChat -> http://{host}:{port}  (ADK model: {ADK_MODEL})")
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()
