# Debugging Assistant CLI — Google ADK + GitHub Copilot SDK

A terminal app that answers natural-language debugging questions about a target
GitHub repository.

- A **Google ADK `LlmAgent`** (a Gemini model by default) drives the conversation.
- It has exactly **one custom function tool**, `ask_copilot(question: str)`, which
  forwards the question to the **GitHub Copilot SDK** (`CopilotClient` + one
  persistent `Session`).
- Copilot runs against a **local clone** of your repo and returns its analysis.

```
You: why does build.py crash when CONFIG is missing?
Assistant: Copilot traced it to config.py:loader() — it indexes os.environ["CONFIG"]
           directly instead of using .get(), so a missing var raises KeyError before
           the default is applied. Guard it with os.environ.get("CONFIG", DEFAULT)...
```

---

## How it works

```
your question
     │
     ▼
ADK LlmAgent (Gemini)  ──calls──▶  ask_copilot(question)
                                        │
                                        ▼
                            CopilotClient + persistent Session
                                        │  (Copilot CLI, working_directory=repo)
                                        ▼
                              local clone of the target repo
```

The ADK agent decides when to call the tool; the tool reuses a single persistent
Copilot session so context carries across questions.

---

## Requirements

- **Python 3.11+** (required by `github-copilot-sdk`; `google-adk` itself supports 3.10+).
- A **Gemini API key** (Google AI Studio) for the ADK agent.
- **GitHub Copilot access** (a Copilot subscription) — unless you use BYOK.
- A **local clone** of the repository you want to debug.

The Python `github-copilot-sdk` wheel **bundles the Copilot CLI**, so you do not
need to install the CLI separately for the SDK to run. (Installing the standalone
`copilot` CLI is only needed if you prefer to sign in interactively — see Auth.)

---

## Project structure

```
github_copilot_sdk_agent/
├── debug_assistant/
│   ├── __init__.py
│   ├── agent.py     # ADK LlmAgent + the ask_copilot tool + persistent Copilot backend
│   ├── main.py      # terminal loop, ADK Runner, lifecycle
│   ├── server.py    # optional FastAPI web UI over the same agent
│   └── static/
│       └── index.html  # browser chat page
├── requirements.txt # pinned, verified versions
├── .env.example     # copy to .env
├── .gitignore
└── README.md
```

---

## Setup

### 1. Create a virtual environment and install (Python 3.11+)

```bash
cd github_copilot_sdk_agent
python3.11 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

This installs `google-adk`, `github-copilot-sdk` (with the bundled Copilot CLI),
and `python-dotenv`.

### 2. Configure environment

```bash
cp .env.example .env
```

Edit `.env`:

- `GOOGLE_API_KEY` — your Gemini key from https://aistudio.google.com/apikey
  (keep `GOOGLE_GENAI_USE_VERTEXAI=FALSE` for AI Studio).
- `TARGET_REPO_PATH` — absolute path to a **local clone** of the repo to debug.
- `COPILOT_GITHUB_TOKEN` — see Auth below.
- `ADK_MODEL` / `COPILOT_MODEL` — optional model overrides.

### 3. Authenticate GitHub Copilot

Pick **one**:

- **Token via env var (simplest, no separate CLI):** set `COPILOT_GITHUB_TOKEN`
  in `.env` to a token with Copilot access. Accepted prefixes: `gho_`, `ghu_`,
  `github_pat_` (classic `ghp_` tokens are **not** supported). The SDK also
  auto-detects `GH_TOKEN` / `GITHUB_TOKEN` if `COPILOT_GITHUB_TOKEN` is unset.
- **Interactive CLI login:** install the standalone Copilot CLI, run `copilot`
  once to sign in via GitHub device flow, then leave `COPILOT_GITHUB_TOKEN`
  blank — the SDK uses your signed-in credentials.

> Auth priority used by the SDK: explicit token → `COPILOT_GITHUB_TOKEN` →
> `GH_TOKEN` → `GITHUB_TOKEN` → signed-in `copilot` CLI user.

### 4. Run

```bash
python -m debug_assistant.main
```

Ask questions at the `You:` prompt. Type `exit`, `quit`, or press Ctrl-C to leave.

### 4b. Run the web UI (optional)

A browser chat UI wraps the **same** `root_agent` and persistent Copilot backend:

```bash
python -m debug_assistant.server      # serves http://127.0.0.1:8000
```

Open <http://127.0.0.1:8000>. It uses the real backend (so the same
`GOOGLE_API_KEY` + Copilot auth apply); the header LEDs show whether each
credential is configured, and tool calls (`ask_copilot(...)`) render inline so
you can watch the agent's decisions. Override the bind address with `WEB_HOST` /
`WEB_PORT`. If a credential is missing, the error is shown in the chat instead of
crashing the server.

```
debug_assistant/
├── server.py          # FastAPI: /api/chat drives the ADK Runner; serves the UI
└── static/index.html  # the chat page (no build step)
```

---

## BYOK (Bring Your Own Key) — optional

Copilot can use your own model-provider key (OpenAI / Azure / Anthropic /
OpenAI-compatible), which **bypasses GitHub Copilot auth and needs no Copilot
subscription**. It is configured via a `provider=` argument on
`create_session()`, and `model` becomes required. This CLI does **not** wire BYOK
in by default (to keep the scope minimal). To enable it, pass a provider config
in `CopilotBackend.start()` in `debug_assistant/agent.py`, e.g.:

```python
# Inside session_kwargs in CopilotBackend.start():
session_kwargs["model"] = "gpt-4"          # required with a custom provider
session_kwargs["provider"] = {
    "type": "openai",                       # "openai" | "azure" | "anthropic"
    "base_url": "https://api.openai.com/v1",
    "api_key": os.environ["OPENAI_API_KEY"],
}
```

(Shape per the Copilot SDK "Custom Providers" docs; verify against your installed
version before relying on it.)

---

## Security note

The Copilot session is created with `PermissionHandler.approve_all`, which
auto-approves Copilot's built-in tools (read file, search, **and shell
commands**) inside `TARGET_REPO_PATH`. This is what lets it inspect your repo
without interactive prompts. Point `TARGET_REPO_PATH` only at a repository you
trust, or replace `approve_all` with a custom permission handler in `agent.py`.

---

## Versions & verification

Written and verified against these exact versions (PyPI, 2026-06-01):

| Package | Version | Verified API used |
|---|---|---|
| `google-adk` | `2.1.0` | `LlmAgent`, `Runner`, `InMemorySessionService`, `run_async`, `event.is_final_response()`, `google.genai.types.Content/Part` |
| `github-copilot-sdk` | `0.3.0` | `CopilotClient(SubprocessConfig(cwd=, github_token=), auto_start=False)`, `client.start()/stop()`, `client.create_session(on_permission_request=, model=)`, `session.send_and_wait()`, `session.disconnect()`, `copilot.generated.session_events.AssistantMessageData.content`, `copilot.session.PermissionHandler.approve_all` |
| `python-dotenv` | `1.2.2` | `load_dotenv()` |

Sources checked (not memory):

- GitHub Copilot SDK: the **v0.3.0 tagged source** —
  `python/README.md`, `python/copilot/client.py`, `python/copilot/session.py`,
  `python/copilot/generated/session_events.py`, `python/copilot/__init__.py` at
  <https://github.com/github/copilot-sdk/tree/v0.3.0>, plus
  <https://pypi.org/project/github-copilot-sdk/>.
- Google ADK: <https://adk.dev> (Agents, Tools, Runtime, model setup) and
  <https://github.com/google/adk-python>.

Resolved API note (verified against the **pinned** v0.3.0, not `main`):

- In `0.3.0`, `CopilotClient` takes a single positional `config` object
  (`SubprocessConfig(cwd=, github_token=)`), **not** `working_directory=` /
  `github_token=` keyword args. The working-directory key is `cwd`. The
  `main`-branch README differs from older tags here, so always verify against the
  tag you actually pin. `AssistantMessageData` is imported from
  `copilot.generated.session_events` (there is no top-level
  `copilot.session_events` module in 0.3.0).

`github-copilot-sdk` is still a `0.x` preview line, so its API may change between
releases — keep the pin in `requirements.txt` and re-verify against the tagged
source before bumping. See `ACCURACY_REPORT.md` for the full audit.

---

## Troubleshooting

- **`copilot` / CLI not found or PATH errors:** the Python SDK bundles the CLI,
  so `pip install` should be enough. If you switched to a local CLI, ensure the
  `copilot` binary is on `PATH` or point the client at it explicitly.
- **Copilot auth failures:** confirm your token type (`gho_` / `ghu_` /
  `github_pat_`, not `ghp_`) and that the account has Copilot access; or run
  `copilot` once to sign in interactively.
- **Gemini auth failures:** confirm `GOOGLE_API_KEY` is set and
  `GOOGLE_GENAI_USE_VERTEXAI=FALSE` for AI Studio keys.
- **"TARGET_REPO_PATH is not a directory":** set it to an absolute path of a
  local clone in `.env`.
- **Python version:** both SDKs require 3.11+. Check with `python --version`.
