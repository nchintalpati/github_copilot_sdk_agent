"""Terminal entrypoint for RepoChat's agent (legacy/optional CLI).

Drives the same ADK ``root_agent`` used by the web app. The agent will list your
GitHub repos; ask it to 'select repository owner/name' to load one, then ask
questions about that repo.

Run from the project root:
    python -m debug_assistant.main
"""
from __future__ import annotations

import asyncio
import uuid

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

# Importing agent triggers its load_dotenv(), so env/.env is already applied.
from debug_assistant.agent import registry, root_agent

APP_NAME = "repochat"
USER_ID = "local-user"


async def run() -> None:
    session_service = InMemorySessionService()
    session_id = f"cli-{uuid.uuid4().hex[:8]}"
    await session_service.create_session(
        app_name=APP_NAME, user_id=USER_ID, session_id=session_id
    )
    runner = Runner(
        agent=root_agent, app_name=APP_NAME, session_service=session_service
    )

    print("RepoChat CLI ready. Ask me to list your repos, then 'select repository "
          "owner/name', then ask questions about it.")
    print("Type 'exit' or 'quit' (or Ctrl-C) to leave.\n")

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
        await registry.stop_all()


def main() -> None:
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        print("\nBye!")


if __name__ == "__main__":
    main()
