"""Terminal entrypoint.

You type a question; the ADK agent decides whether to call the ``ask_copilot``
tool (it almost always will) and prints the answer.

Run from the project root:

    python -m debug_assistant.main
"""

from __future__ import annotations

import asyncio
import os
import uuid

# google.adk imports — verified against adk.dev "Runtime" and google/adk-python.
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

# Importing agent triggers its load_dotenv(), so env/.env is already applied.
from debug_assistant.agent import TARGET_REPO_PATH, copilot_backend, root_agent

APP_NAME = "debug_assistant"
USER_ID = "local-user"


async def run() -> None:
    if not os.path.isdir(TARGET_REPO_PATH):
        raise SystemExit(
            f"TARGET_REPO_PATH is not a directory: {TARGET_REPO_PATH!r}\n"
            "Set it in .env to a local clone of the repository you want to debug."
        )

    # ADK session + runner. ``InMemorySessionService`` keeps the ADK-side
    # conversation in memory; the Copilot-side context lives in its own
    # persistent session. Verified: adk.dev examples (create_session + Runner).
    session_service = InMemorySessionService()
    session_id = f"cli-{uuid.uuid4().hex[:8]}"
    await session_service.create_session(
        app_name=APP_NAME, user_id=USER_ID, session_id=session_id
    )
    runner = Runner(
        agent=root_agent, app_name=APP_NAME, session_service=session_service
    )

    # Open the persistent Copilot client/session up front so authentication or
    # repo-path problems surface immediately instead of on the first question.
    await copilot_backend.start()

    print(f"Debugging assistant ready. Target repo: {TARGET_REPO_PATH}")
    print("Ask a question. Type 'exit' or 'quit' (or Ctrl-C) to leave.\n")

    try:
        while True:
            try:
                question = input("You: ").strip()
            except EOFError:
                break
            if not question:
                continue
            if question.lower() in {"exit", "quit"}:
                break

            message = types.Content(role="user", parts=[types.Part(text=question)])

            # Drive the agent and print its final response. ``run_async`` streams
            # events; ``event.is_final_response()`` marks the agent's final turn.
            # Verified loop shape: adk.dev run_async examples.
            async for event in runner.run_async(
                user_id=USER_ID, session_id=session_id, new_message=message
            ):
                if (
                    event.is_final_response()
                    and event.content
                    and event.content.parts
                ):
                    text = event.content.parts[0].text
                    if text:
                        print(f"\nAssistant: {text}\n")
    finally:
        await copilot_backend.stop()


def main() -> None:
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        print("\nBye!")


if __name__ == "__main__":
    main()
