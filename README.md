# RepoChat — A2UI + AG-UI + Google ADK 2.0 repository Q&A

A streaming web chatbot where you **pick one of your own GitHub repositories** from
an agent-rendered picker and **ask questions about its code**. The agent clones the
chosen repo on demand and uses the **GitHub Copilot SDK** to analyze it, streaming
answers to a **custom React UI** over the **AG-UI** protocol, with rich **A2UI**
generative-UI surfaces (repo picker, overview card, code-citation cards, follow-up
chips) rendered inline in the chat.

```
You:        (open the app) → the agent greets and shows an A2UI picker of your repos
You:        (click a repo) → "Cloning & indexing…" → an overview card appears
You:        why does auth fail on refresh?
Assistant:  It's in auth.py:42 — the token isn't re-validated…   ┌── A2UI code card ──┐
                                                                 │ auth.py:40-44      │
                                                                 │ if not token: ...  │
            [What refreshes it?] [Show the fix]   ← A2UI chips   └────────────────────┘
```

This is the evolution of the original single-repo **Debugging Assistant CLI**. The
CLI still ships (legacy, see below); the primary experience is now the web app.

---

## Architecture

```
Browser · custom React + Vite
  ├─ @ag-ui/client HttpAgent (SSE)   — sends user messages, opens the event stream
  ├─ chat thread                     — streams tokens + a "preparing…" indicator
  └─ custom A2UI v0.9 renderer       — maps A2UI components → native React widgets
        ▲ click a repo card / chip → its prompt is sent back as the next message
        ▼ SSE: streamed text + tool events + A2UI surfaces (as STATE_DELTA)
Backend · FastAPI
  └─ ag_ui_adk middleware            — /chat (SSE); translates ADK events ↔ AG-UI events
        ⇅
Agent · Google ADK 2.0 LlmAgent (Gemini)
  ├─ list_my_repositories()          — GitHub API → your repos → emits A2UI picker
  ├─ select_repository(full_name)    — clone-on-demand → emits A2UI overview card
  ├─ ask_copilot(question)           — Copilot session → emits A2UI code card + chips
  ├─ before/after_tool_callback      — track the active tool in session state
  ├─ App(plugins=[LatencyPlugin()])  — ADK 2.0 plugin system (logs tool latency)
  └─ session state["surfaces"]       — surfaces appended here → streamed as STATE_DELTA
        ⇅
GitHub REST API                      — GET /user/repos, GET /repos/{owner}/{repo}
GitHub Copilot SDK (per-repo)        — CopilotClient + Session, cwd = a temp clone
        ⇣
git clone --depth 1 → temp dir, cached per repo, cleaned up on shutdown
```

### How A2UI travels over AG-UI
The agent's tools build **A2UI v0.9** surfaces (validated by `a2ui-agent-sdk`) and
append them to ADK session `state["surfaces"]`. ADK records a state delta; the
`ag_ui_adk` middleware streams it to the browser as an AG-UI `STATE_DELTA` event
carrying the full surface list as native JSON. The frontend reconciles surfaces by
id and renders each one inline via a small custom A2UI renderer. Interactive
components (repo cards, follow-up chips) carry a `prompt` the UI sends back as the
next user message.

### ADK 2.0 features showcased
- **Plugin system** — `LatencyPlugin(BasePlugin)` registered via `App(plugins=[...])`
  + `ADKAgent.from_app(...)`, logging each tool's latency.
- **Tool callbacks** — `before_tool_callback` / `after_tool_callback` driving the
  "preparing…" UI state.
- **Session state** — the active repo and the A2UI surface list live in session state
  and stream to the client as deltas.
- **Streaming** — answers stream token-by-token via `run_async`.

---

## Project structure

```
github_copilot_sdk_agent/
├── debug_assistant/            # Python backend
│   ├── github_repos.py         # GitHub REST: list your repos + repo metadata (httpx)
│   ├── a2ui_surfaces.py        # build + validate A2UI v0.9 surfaces
│   ├── copilot_backend.py      # multi-repo clone-on-demand Copilot registry
│   ├── observability.py        # ADK 2.0 LatencyPlugin
│   ├── agent.py                # ADK 2.0 LlmAgent: tools, callbacks, instruction
│   ├── server.py               # FastAPI + ag_ui_adk SSE endpoint; serves web/dist
│   └── main.py                 # legacy/optional terminal CLI (same agent)
├── web/                        # React + Vite + TS frontend
│   └── src/
│       ├── agui/               # useAguiChat hook + pure timeline reducer
│       ├── a2ui/               # A2UI v0.9 types + custom renderer
│       ├── components/         # Chat, PreparingCard
│       └── App.tsx, main.tsx, theme.css
├── tests/                      # pytest suite (backend)
├── requirements.txt
├── .env.example
└── docs/superpowers/           # design spec + implementation plan
```

---

## Requirements

- **Python 3.11+** and **Node.js 18+**.
- A **Gemini API key** (Google AI Studio) for the ADK agent.
- A **GitHub token** with `repo` read scope — used to list your repos and clone the
  one you pick. Accepted prefixes: `gho_`, `ghu_`, `github_pat_` (classic `ghp_` is
  not supported for the Copilot side).
- **GitHub Copilot access** (a Copilot subscription) for the code analysis — unless
  you wire up BYOK in `copilot_backend.py`.

---

## Setup

### 1. Backend (Python)

```bash
cd github_copilot_sdk_agent
python3.11 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env`:

- `GOOGLE_API_KEY` — your Gemini key from https://aistudio.google.com/apikey
  (keep `GOOGLE_GENAI_USE_VERTEXAI=FALSE` for AI Studio).
- `COPILOT_GITHUB_TOKEN` — a GitHub token with `repo` **read** access, used for the
  GitHub REST API (listing your repos) and `git clone`. A fine-grained PAT works
  here. (The app also falls back to `GH_TOKEN` / `GITHUB_TOKEN`.)
- **Copilot auth is separate.** The Copilot service does **not** accept fine-grained
  PATs, so RepoChat never sends the token above to Copilot. The Copilot session uses
  your **signed-in `copilot` CLI login** — run the Copilot CLI once and `/login`
  (device flow). Only set `COPILOT_OAUTH_TOKEN` if you have a real Copilot OAuth
  token (headless/CI). Your account needs an active Copilot subscription.
- `ADK_MODEL` / `COPILOT_MODEL` — optional model overrides.
- `REPOCHAT_CLONE_ROOT` — optional dir for on-demand clones (a temp dir is used if
  unset).

### 2. Frontend (Node)

```bash
cd web
npm install
```

---

## Run

### Development (two processes, hot reload)

```bash
# Terminal 1 — backend (http://127.0.0.1:8000)
source .venv/bin/activate
python -m debug_assistant.server

# Terminal 2 — frontend (Vite dev server; proxies /chat to the backend)
cd web
npm run dev
```

Open the Vite URL it prints. The agent greets you and shows the **A2UI repo picker**.
Pick a repo, wait for the overview card, then ask questions about the code.

### Production (single process)

```bash
cd web && npm run build          # produces web/dist
cd ..
source .venv/bin/activate
python -m debug_assistant.server # serves the built UI + /chat at http://127.0.0.1:8000
```

Override the bind address with `WEB_HOST` / `WEB_PORT`.

### Health check

`GET /api/health` reports readiness:

```json
{ "ok": true, "adk_model": "gemini-2.5-flash",
  "google_api_key_set": true, "github_token_set": true }
```

If `github_token_set` is `false`, set `COPILOT_GITHUB_TOKEN` (or `GH_TOKEN` /
`GITHUB_TOKEN`) in `.env`. Missing-token / clone / Copilot / Gemini errors are
surfaced **in the chat** (as an A2UI error card), not as an HTTP 500.

### Legacy terminal CLI (optional)

The same agent is available as a terminal app:

```bash
python -m debug_assistant.main
```

Ask it to list your repos, then "select repository owner/name", then ask questions.
Type `exit`/`quit` or Ctrl-C to leave.

---

## Testing

```bash
# Backend
source .venv/bin/activate && pytest -q
# Frontend
cd web && npm run test
```

---

## Versions

Written and verified against (installed on 2026-06-02):

| Package | Version |
|---|---|
| `google-adk` | `2.1.0` |
| `github-copilot-sdk` | `0.3.0` (imported as `copilot`) |
| `a2ui-agent-sdk` | `0.2.1` (namespace `a2ui`) |
| `ag-ui-adk` | `0.6.5` |
| `ag-ui-protocol` | `0.1.19` |
| `@ag-ui/client` | `0.0.55` |

ADK, Copilot, A2UI, and AG-UI are all fast-moving lines — pin these versions and
re-verify the real API against the installed packages before bumping. The full
design and the task-by-task implementation plan live under
`docs/superpowers/specs/` and `docs/superpowers/plans/`.

---

## Security note

Each per-repo Copilot session is created with `PermissionHandler.approve_all`, which
auto-approves Copilot's built-in tools (read file, search, **and shell commands**)
inside that repo's clone. Clones are created from repos **you** select via your own
token. Review `copilot_backend.py` if you want a stricter permission handler.
