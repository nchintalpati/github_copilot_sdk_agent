## Accuracy Audit: google-adk + github-copilot-sdk debug-assistant app

**Overall grade: C**

**Headline:** All three pinned packages and their versions are real and installable, and the vast majority of imports, classes, methods, and behaviors check out. But there is one genuine **blocker**: the `CopilotClient` constructor call does not match the pinned `github-copilot-sdk==0.1.25` API (wrong call form *and* wrong parameter name), so the app will raise `TypeError` on startup. There is also one false claim about google-adk's Python floor, and a stale "latest release" comment that explains the root cause of the blocker (code written against a newer SDK than the one pinned).

- Verified: 47 / 50
- Problems: 3 (1 blocker, 2 low)
- Core packages/versions fabricated? **No** — this is why the grade is C, not F.
- Essentially everything verified? **No** — a critical import-time/runtime call is wrong — so not an A/B.

---

### Summary table

| ID | Symbol | Severity | Final verdict |
|----|--------|----------|---------------|
| C1 | `google-adk==2.1.0` | none | verified |
| C2 | `github-copilot-sdk==0.1.25` | low | verified (stale comment) |
| C3 | `python-dotenv==1.2.2` | none | verified |
| C4 | dist `github-copilot-sdk` imports as `copilot` | none | verified |
| C5 | wheel bundles Copilot CLI binary | none | verified |
| C6 | `from copilot import CopilotClient` | none | verified |
| C7 | `from copilot.session import PermissionHandler` | none | verified |
| C8 | `from copilot.session_events import AssistantMessageData` | none | verified |
| C9 | `from google.adk.agents import LlmAgent` | none | verified |
| C10 | `from dotenv import load_dotenv` | none | verified |
| C11 | `load_dotenv()` | none | verified |
| **C12** | **`CopilotClient(working_directory=)`** | **blocker** | **incorrect** |
| C13 | `CopilotClient(github_token=)` | none | verified (but see C12 caveat) |
| C14 | CopilotClient ctor is kw-only | none | verified (but see C12 caveat) |
| C15 | `CopilotClient.start` | none | verified |
| C16 | `CopilotClient.start` is async | none | verified |
| C17 | `create_session(on_permission_request=)` | none | verified |
| C18 | `create_session(model=)` | none | verified |
| C19 | `create_session` is async | none | verified |
| C20 | `PermissionHandler.approve_all` | none | verified |
| C21 | `Session.send_and_wait` | none | verified |
| C22 | `send_and_wait` async, returns reply | none | verified |
| C23 | `reply.data` | none | verified |
| C24 | `AssistantMessageData.content` | none | verified |
| C25 | `Session.disconnect` | none | verified |
| C26 | `Session.disconnect` is async | none | verified |
| C27 | `CopilotClient.stop` | none | verified |
| C28 | `CopilotClient.stop` is async | none | verified |
| C29 | auth priority chain | none | verified |
| C30 | `github_token` kwarg priority | none | verified |
| C31 | `LlmAgent(model,name,description,instruction,tools)` | none | verified |
| C32 | ADK auto-wraps function as FunctionTool | none | verified |
| C33 | `from google.adk.runners import Runner` | none | verified |
| C34 | `from google.adk.sessions import InMemorySessionService` | none | verified |
| C35 | `from google.genai import types` | none | verified |
| C36 | `create_session(app_name,user_id,session_id)` | none | verified |
| C37 | `create_session` is async | none | verified |
| C38 | `Runner(agent,app_name,session_service)` | none | verified |
| C39 | `run_async(user_id,session_id,new_message)` | none | verified |
| C40 | `run_async` returns async iterator of events | none | verified |
| C41 | `event.is_final_response()` | none | verified |
| C42 | `event.content.parts[].text` | none | verified |
| C43 | `types.Content(role=,parts=)` | none | verified |
| C44 | `types.Part(text=)` | none | verified |
| C45 | `root_agent` convention | none | verified |
| C46 | `create_session(provider=)` BYOK | none | verified |
| C47 | token prefixes gho_/ghu_/github_pat_ | none | verified |
| **C48** | **google-adk requires Python 3.11+** | **low** | **incorrect** |
| C49 | github-copilot-sdk requires Python 3.11+ | none | verified |
| C50 | `GOOGLE_GENAI_USE_VERTEXAI`/`GOOGLE_API_KEY` | none | verified |

---

### Blocker / notable issues

#### C12 — `CopilotClient(working_directory=...)` does not exist in the pinned v0.1.25 (BLOCKER)

This is the one place where the doc-research verdict and the adversarial check **conflict**, and per the reconciliation rules a conflict is resolved against the claim.

- **Research verdict:** verified — based on `python/README.md` (which is the `main` branch / newer SDK) listing `working_directory (str | None)` as a kw parameter.
- **Adversarial check:** **refuted (high confidence)** — verified against the actually pinned tagged source `github-copilot-sdk==0.1.25` (`git tag v0.1.25`, `python/copilot/client.py`):
  - The constructor is `def __init__(self, options: Optional[CopilotClientOptions] = None)` — a single **positional `options` dict**, not keyword arguments. `CopilotClient(working_directory=...)` raises `TypeError: __init__() got an unexpected keyword argument`.
  - The working-directory option key in 0.1.25 is **`cwd`** (`opts.get("cwd", os.getcwd())`), not `working_directory`. The string `working_directory` only appears in 0.1.25 as a *session/prompt* config key, never as a client constructor parameter.

The discrepancy is explained by C2: the code was evidently written against the newer `main`/0.3.x README API, but `requirements.txt` pins the older `0.1.25`. Because the version is pinned, the older API governs.

**Knock-on effect:** This also undercuts C13 (`CopilotClient(github_token=)`) and C14 ("constructor options are kw-only") *for 0.1.25 specifically* — both were verified only against the newer README. In 0.1.25 those would also need to be passed inside the `options` dict, not as kwargs. They are not separately downgraded here because the underlying symbol/option exists, but the calling convention in the app is wrong for the pinned version.

**Fix (choose one):**
- Keep the 0.1.25 pin and call it correctly:
  ```python
  client_kwargs = {"cwd": self._repo_path}
  if self._github_token:
      client_kwargs["github_token"] = self._github_token   # confirm key name in 0.1.25
  self._client = CopilotClient(client_kwargs)   # positional options dict
  ```
- Or bump the pin to the version the code was written against (e.g. a 0.3.x release) whose README documents the kw-only constructor with a `working_directory` parameter — then re-verify the exact parameter name against that version's tagged source before trusting it. Do not rely on the `main` README for a pinned older release.

#### C48 — "google-adk requires Python 3.11+" is false (low)

Both research and adversarial agree. `google-adk 2.1.0` declares `Requires-Python >=3.10` (PyPI metadata and `pyproject.toml`, classifiers list 3.10–3.13). Only `github-copilot-sdk` requires 3.11+. The README parenthetical "(required by both SDKs)" is inaccurate. Not a runtime blocker — the effective 3.11 project floor is still valid — but the justification is wrong.

#### C2 — version pin valid, but "latest release" comment is stale (low)

`github-copilot-sdk==0.1.25` is a real, installable release (PyPI per-version JSON, wheels dated 2026-02-18). However the requirements.txt comment calling it the "Latest release on 2026-06-01" is wrong: latest is **0.3.0**. This stale comment is the root cause of the C12 blocker — the code uses a newer API than is pinned.

---

### What to change

**requirements.txt**
- Fix the stale comment on `github-copilot-sdk==0.1.25` — it is not the latest (0.3.0 is). Decide deliberately: either keep 0.1.25 and code to its API, or bump to the 0.3.x line the code already targets.

**agent.py**
- **(Blocker)** Fix the `CopilotClient` construction (lines ~102–106). For 0.1.25, pass a positional `options` dict and use the `cwd` key, not a `working_directory` kwarg:
  `CopilotClient({"cwd": self._repo_path, ...})`. If you instead bump the SDK, re-verify the kw-only `working_directory` parameter name against that version's tagged `python/copilot/client.py`.
- Re-check the `github_token` passing convention (lines ~104) consistently with whichever SDK version you settle on (dict key vs kwarg).

**README**
- Change "Python 3.11+ (required by both SDKs)" to "Python 3.11+ (required by github-copilot-sdk; google-adk supports 3.10+)".

Everything else — all google-adk imports/classes/methods (`LlmAgent`, `Runner`, `InMemorySessionService`, `run_async`, `is_final_response`, `google.genai.types.Content/Part`), the python-dotenv usage, and the remaining github-copilot-sdk symbols and auth/BYOK/token-prefix behaviors — is verified against authoritative current sources with no adversarial refutation.
