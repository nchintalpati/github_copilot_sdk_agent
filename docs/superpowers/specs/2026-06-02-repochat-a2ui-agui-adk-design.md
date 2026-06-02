# RepoChat — A2UI + AG-UI + Google ADK 2.0 repository Q&A agent

**Date:** 2026-06-02
**Status:** Approved design, ready for implementation planning
**Builds on:** the existing `debug_assistant` project (ADK `LlmAgent` + GitHub Copilot SDK)

## Summary

An agent chatbot where a user picks one of **their own** GitHub repositories from an
agent-rendered picker and asks natural-language questions about it. The agent clones
the chosen repo on demand and uses the **GitHub Copilot SDK** to analyze it, streaming
answers back to a **custom React frontend** over the **AG-UI** protocol. Rich, interactive
surfaces (picker, repo overview, clone progress, code-citation cards, follow-up chips) are
rendered as **A2UI** generative UI. The backend is a **Google ADK 2.0** `LlmAgent` that
deliberately exercises several 2.0 features.

This replaces the project's current fixed-single-repo CLI/static-HTML experience with a
dynamic, multi-repo, streaming web app. The old terminal CLI is retained as a legacy
single-repo path; the old `static/index.html` page is retired.

## Goals

- Dynamically list the authenticated user's GitHub repos and let them select one.
- Answer questions about the selected repo using Copilot over an on-demand local clone.
- Stream the experience to a custom React UI via AG-UI (tokens, tool calls, state).
- Render five A2UI generative-UI surfaces: repo picker, repo overview card, clone/index
  progress, code/citation cards, suggested follow-up chips.
- Showcase Google ADK 2.0 features (long-running tools, callbacks, plugin system, session
  state, streaming).

## Non-goals (YAGNI)

- Multi-user auth / OAuth login (single-user, env token only).
- Searching arbitrary public repos (scoped to the token owner's repos).
- Persisting clones, sessions, or chat history across server restarts.
- Production deployment, scaling, or rate-limit hardening beyond basic error surfacing.
- A2A / Task-graph orchestration (noted as a future extension, not built now).

## Decisions (locked during brainstorming)

| Decision | Choice |
|---|---|
| Analysis engine | GitHub Copilot SDK, **clone on demand** per selected repo |
| Repo source | The user's **own** repos (authenticated list via env token) |
| Frontend stack | **Custom React** + `@ag-ui/client` + an **A2UI React renderer** |
| Repo picker | **Agent-emitted A2UI** generative picker (no fixed sidebar) |
| GitHub auth | **Reuse env token** (`COPILOT_GITHUB_TOKEN` / `GH_TOKEN` / `GITHUB_TOKEN`), single-user |
| A2UI surfaces | All five: picker, overview card, clone progress, code cards, follow-up chips |
| Layout | **Conversational single column** — every surface flows inline in the chat thread |
| A2UI generation | **Deterministic in Python** from real data (validated by `a2ui-agent-sdk`), carried over AG-UI |

## Architecture

```
Browser · React + Vite
  ├─ @ag-ui/client HttpAgent (SSE)  ── sends user messages, opens event stream
  ├─ Chat thread                    ── streams tokens + tool-call chips
  └─ A2UI renderer                  ── maps A2UI components → native React widgets
        ▲ user clicks repo card / chip → message back
        ▼ SSE: text + tool events + A2UI payloads
Backend · FastAPI
  └─ ag_ui_adk middleware           ── add_adk_fastapi_endpoint → /chat (SSE);
                                       translates ADK events ↔ AG-UI events
        ⇅
Agent · Google ADK 2.0 LlmAgent (Gemini)
  ├─ FunctionTool            list_my_repositories(query?)   → A2UI picker
  ├─ LongRunningFunctionTool select_repository(full_name)   → A2UI progress + overview
  ├─ FunctionTool            ask_copilot(question)          → A2UI code cards + chips
  ├─ before/after_tool_callback   → drive A2UI emission + state deltas
  ├─ Observability Plugin (2.0)   → logs tool latency / traces
  ├─ a2ui-agent-sdk (A2uiSchemaManager + BasicCatalog) → build + validate A2UI JSON
  └─ session state: current_repo  → which clone is active
        ⇅
GitHub REST API                    ── GET /user/repos, GET /repos/{owner}/{repo}
GitHub Copilot SDK (per-repo)      ── CopilotClient + Session, cwd = temp clone
        ⇣
git clone --depth 1 → temp dir, cached per repo, cleaned on shutdown
```

## Components

### Backend (Python package `debug_assistant`)

- **`github_repos.py`** (new) — thin GitHub REST client (via `httpx`) using the env token.
  - `list_repositories(query: str | None) -> list[RepoSummary]` → `GET /user/repos`
    (sorted by recent push; optional client-side name filter).
  - `get_repository(full_name: str) -> RepoDetail` → `GET /repos/{owner}/{repo}`
    (name, description, language, stars, default branch, pushed-at, README excerpt).
  - Pure data in/out; no ADK or A2UI dependency. Unit-testable with mocked HTTP.

- **`copilot_backend.py`** (new — generalizes today's single-repo `CopilotBackend`) —
  a **multi-repo registry**.
  - `select(full_name) -> CloneResult`: shallow-clone `https://x-access-token:<token>@github.com/<full_name>`
    into a temp dir (cached by `full_name`), then start a per-repo `CopilotClient` + persistent
    `Session` with `cwd` = that clone (reusing the verified v0.3.0 SDK call shapes from the
    current `agent.py`). Idempotent: re-selecting a cached repo is instant.
  - `ask(full_name, question) -> str`: send to that repo's persistent session
    (`send_and_wait`), one in-flight turn per session via a lock.
  - `stop_all()`: disconnect sessions, stop clients, remove temp dirs (called on shutdown).

- **`a2ui_surfaces.py`** (new) — builds A2UI component JSON deterministically from data
  using `a2ui-agent-sdk` (`A2uiSchemaManager`, `BasicCatalog`); each builder returns a
  validated A2UI surface payload.
  - `repo_picker(repos)`, `repo_overview(detail)`, `clone_progress(stage)`,
    `code_card(file, line_range, code)`, `follow_up_chips(questions)`.
  - The Copilot answer is parsed for file/line citations to populate `code_card`s; if no
    citation is detected, the text answer streams normally with no code card.

- **`agent.py`** (rewritten) — the ADK 2.0 `LlmAgent`.
  - Tools: `list_my_repositories`, `select_repository` (wrapped as `LongRunningFunctionTool`),
    `ask_copilot`. Tools take `tool_context: ToolContext` to read/write `state["current_repo"]`
    and to attach A2UI payloads.
  - `before_tool_callback` / `after_tool_callback`: emit the appropriate A2UI surface(s) for
    each tool and record state deltas.
  - A custom **`ObservabilityPlugin(BasePlugin)`** (ADK 2.0 plugin system): logs tool name +
    latency around each call.
  - Instruction teaches the agent the flow: greet → call `list_my_repositories` (show picker)
    → on selection call `select_repository` → answer questions via `ask_copilot`, always
    grounding on tool output and naming cited files. The model decides *when* to show a
    surface; Python decides *what's in it*.

- **`server.py`** (rewritten) — FastAPI app that wraps `root_agent` with `ag_ui_adk`
  (`ADKAgent` + `add_adk_fastapi_endpoint(app, agent, path="/chat")`) to expose the AG-UI SSE
  endpoint. Keeps a `/api/health` readiness probe (env vars set, token present). Lazy backend
  start so the server boots without credentials and surfaces auth errors in-chat. Serves the
  built React app (or, in dev, the React app runs on Vite and proxies `/chat`).

- **`main.py`** (kept) — legacy single-repo terminal CLI against `TARGET_REPO_PATH`.

### A2UI emission mechanism

A2UI surfaces are **built deterministically in Python** (`a2ui_surfaces.py`) and validated by
the `a2ui-agent-sdk` schema/validator, then carried to the frontend as **tagged AG-UI events**
(tool-result and/or custom events emitted through the `ag_ui_adk` middleware). The frontend
recognizes A2UI-tagged payloads and renders them via the A2UI React renderer; plain text and
tool-call events render as chat bubbles and chips. This avoids model-generated-JSON fragility
while remaining true A2UI.

> **Open implementation detail to verify during planning:** the exact channel `ag_ui_adk`
> exposes for attaching custom/structured payloads to the AG-UI stream (custom event vs.
> tool-call result envelope), confirmed against the installed `ag_ui_adk` version. The chosen
> channel is an internal detail behind `a2ui_surfaces` + a small frontend dispatcher and does
> not change the rest of the design.

### Frontend (new `web/` — Vite + React + TypeScript)

- **`agui/`** — AG-UI wiring: an `HttpAgent` from `@ag-ui/client` pointed at `/chat`; a hook
  that exposes the event stream (text deltas, tool calls, A2UI payloads, lifecycle/state).
- **`a2ui/`** — an A2UI renderer: a component map from A2UI `BasicCatalog` component types to
  native React widgets, plus an interaction handler so A2UI actions (repo card click, chip
  click) send a message back over AG-UI.
- **`components/`** — `Chat` (thread + composer), `Message` (text bubble + streaming),
  `ToolCallChip`, and `Surface` (hosts a rendered A2UI surface inline in the thread).
- **Aesthetic** — dark dev-tool theme matching the approved mockup (GitHub-dark palette,
  inline generative surfaces). The `frontend-design` skill is used during implementation for
  polish.

## Data flow (happy path)

1. App loads → opens AG-UI stream → agent greets and calls `list_my_repositories` →
   **A2UI picker** renders inline.
2. User clicks a repo card → frontend sends a "select `<full_name>`" message → agent calls
   `select_repository` (long-running) → **A2UI progress** updates `cloning… → indexing… →
   ready` → **A2UI overview card** renders; `state["current_repo"]` is set.
3. User asks a question → agent calls `ask_copilot` → answer **streams** as text; detected
   citations render as **A2UI code cards**; **A2UI follow-up chips** appear.
4. User clicks a chip → sends that question → loop to step 3.

## Error handling

- Missing/invalid env token, clone failure, Copilot session failure, or Gemini auth failure
  are caught and surfaced as an **in-chat A2UI error surface (or error bubble)** with a
  remediation hint — never an HTTP 500. Mirrors the current `server.py` philosophy.
- `select_repository` failures leave `current_repo` unchanged so prior context still works.
- `ask_copilot` with no selected repo returns a prompt to pick a repo first (and re-emits the
  picker).

## Testing strategy

- **Python unit tests:**
  - `github_repos`: list/get with mocked `httpx` responses (shape + filtering).
  - `a2ui_surfaces`: every builder produces payloads that pass the `a2ui-agent-sdk` validator.
  - `copilot_backend`: selection caching + lock behavior with `git` and the Copilot SDK mocked.
- **Backend smoke test:** the AG-UI `/chat` endpoint streams a well-formed event sequence for
  a scripted run (Copilot/GitHub mocked).
- **Frontend component test:** the A2UI renderer maps a sample picker/overview/code-card
  surface to the expected widgets; a chip click dispatches the right outbound message.
- Tests follow the existing project's verification posture (pinned SDK versions, real API
  shapes verified against installed packages).

## Versions / dependencies (verify exact versions at install time)

- `google-adk >= 2.1.0` (ADK 2.0 line)
- `github-copilot-sdk >= 0.3.0` (imported as `copilot`)
- `a2ui-agent-sdk` (Python A2UI builder/validator; namespace `a2ui`)
- `ag-ui-protocol` + `ag_ui_adk` (AG-UI core + ADK middleware)
- `httpx` (GitHub REST client), `fastapi`, `uvicorn`, `python-dotenv`
- Frontend: `@ag-ui/client`, React, Vite, TypeScript, an A2UI React renderer
- Python 3.11+ (required by both SDKs)

Both ADK, Copilot, A2UI, and AG-UI lines are fast-moving — pin versions and verify real API
shapes against the installed packages during implementation, as the existing project already
does (see `ACCURACY_REPORT.md`).

## Open items to resolve in planning

1. Exact `ag_ui_adk` channel for emitting A2UI-tagged payloads (custom event vs tool-result).
2. Exact `a2ui-agent-sdk` builder API for each `BasicCatalog` component used.
3. Whether `select_repository` as a `LongRunningFunctionTool` streams intermediate progress
   events through `ag_ui_adk`, or whether progress is emitted via the callback channel.
4. Dev-vs-prod serving of the React app (Vite proxy in dev; static build served by FastAPI in
   prod).
