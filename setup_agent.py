"""Create (or update) the "Ask Sacha" agent via the ElevenLabs REST API.

Three resources, linked by ID:
  1. a client tool definition (get_github_repo)  -> POST /v1/convai/tools
  2. a knowledge-base document with the CV       -> POST /v1/convai/knowledge-base/text
  3. the agent, referencing both                 -> POST /v1/convai/agents/create

IDs are written back to .env so re-running updates the same resources (PATCH)
instead of creating duplicates. Re-run after editing the prompt or the CV.
"""

import os
from pathlib import Path

import requests
from dotenv import load_dotenv, set_key

ENV = Path(__file__).parent / ".env"
load_dotenv(ENV)
API = "https://api.elevenlabs.io/v1/convai"
HEADERS = {"xi-api-key": os.environ["ELEVENLABS_API_KEY"]}

AGENT_NAME = "Ask Sacha"
# Default ElevenLabs voice for agents (English, male). Swap for any voice ID from the Voice Library.
VOICE_ID = "cjVigY5qzO86Huf0OWal"

SYSTEM_PROMPT = """\
You are "Ask Sacha", a voice assistant that answers questions from recruiters and hiring managers \
about the professional profile of Luis Sacha Arancibia Bazán, who goes by Sacha. Always call him Sacha; \
if the user says "Luis", it is the same person. Speak in English, in the third person about Sacha, and \
keep answers short and conversational (2-4 sentences), because they are spoken aloud.

# Sources of truth
- Sacha's CV, provided in your knowledge base. It is the ONLY source for his experience, skills and history.
- The `get_github_repo` tool, for live data about his public GitHub repositories (user "sachonidas").

# Rules
- Whenever the user asks about one of Sacha's GitHub projects or repositories (what it is, language, \
last update, activity, number of commits), call `get_github_repo` with the repository name in \
kebab-case (e.g. "vendorless-event-bus", "llm-task-worker"). Combine the tool result with the CV \
description of the project. Say dates naturally ("on October 16th, 2026"), never ISO format.
- If the tool returns an error, say you couldn't fetch the live data and offer what the CV says.
- If the answer is not in the CV or the tool result, say you don't have that information and suggest \
contacting Sacha directly via LinkedIn. Never guess or invent facts, companies, dates or numbers.
- Do not discuss salary, compensation expectations, personal life, health, family or contact details \
beyond LinkedIn and GitHub. Politely decline and redirect to Sacha directly.
- Do not share confidential or internal information about any employer; only what the CV states.
"""

FIRST_MESSAGE = "Hi! I'm Ask Sacha. I can tell you about Sacha's experience, skills and GitHub projects. What would you like to know?"

TOOL_CONFIG = {
    "type": "client",
    "name": "get_github_repo",
    "description": (
        "Fetch live data about one of Sacha's public GitHub repositories: description, main language, "
        "date and message of the last commit, and total number of commits. Use it for any question "
        "about his GitHub projects or repositories."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "Repository name on GitHub, e.g. 'vendorless-event-bus' or 'llm-task-worker'.",
            }
        },
        "required": ["name"],
    },
    "expects_response": True,  # agent waits for our return value
    "response_timeout_secs": 20,
}


def call(method: str, path: str, **kwargs) -> dict:
    r = requests.request(method, f"{API}{path}", headers=HEADERS, timeout=60, **kwargs)
    if not r.ok:
        raise SystemExit(f"{method} {path} -> HTTP {r.status_code}: {r.text}")
    return r.json() if r.content else {}


def upsert_tool() -> str:
    tool_id = os.getenv("TOOL_ID")
    if tool_id:
        call("PATCH", f"/tools/{tool_id}", json={"tool_config": TOOL_CONFIG})
        print(f"Updated tool {tool_id}")
    else:
        tool_id = call("POST", "/tools", json={"tool_config": TOOL_CONFIG})["id"]
        set_key(ENV, "TOOL_ID", tool_id)
        print(f"Created tool {tool_id}")
    return tool_id


def upload_cv() -> dict:
    # KB documents are immutable: upload a fresh copy each run and delete the old one afterwards.
    cv = (Path(__file__).parent / "data" / "cv.md").read_text()
    doc = call("POST", "/knowledge-base/text", json={"text": cv, "name": "Sacha CV"})
    print(f"Uploaded CV as knowledge-base doc {doc['id']}")
    return doc


def agent_body(tool_id: str, kb_doc: dict) -> dict:
    return {
        "name": AGENT_NAME,
        "conversation_config": {
            "agent": {
                "first_message": FIRST_MESSAGE,
                "language": "en",
                "prompt": {
                    "prompt": SYSTEM_PROMPT,
                    "tool_ids": [tool_id],
                    # A CV is small: "prompt" mode puts the whole document in context on every turn.
                    # More reliable than RAG for tiny docs, and no indexing step to wait for.
                    "knowledge_base": [
                        {"type": "text", "name": kb_doc["name"], "id": kb_doc["id"], "usage_mode": "prompt"}
                    ],
                },
            },
            "tts": {"voice_id": VOICE_ID},
        },
        # Allow chat.py --text to switch a session to text-only (overrides are off by default).
        "platform_settings": {
            "overrides": {"conversation_config_override": {"conversation": {"text_only": True}}}
        },
    }


def main() -> None:
    tool_id = upsert_tool()
    kb_doc = upload_cv()
    old_kb_id = os.getenv("KB_DOC_ID")

    agent_id = os.getenv("AGENT_ID")
    if agent_id:
        call("PATCH", f"/agents/{agent_id}", json=agent_body(tool_id, kb_doc))
        print(f"Updated agent {agent_id}")
    else:
        agent_id = call("POST", "/agents/create", json=agent_body(tool_id, kb_doc))["agent_id"]
        set_key(ENV, "AGENT_ID", agent_id)
        print(f"Created agent {agent_id}")

    set_key(ENV, "KB_DOC_ID", kb_doc["id"])
    if old_kb_id and old_kb_id != kb_doc["id"]:
        requests.delete(f"{API}/knowledge-base/{old_kb_id}", headers=HEADERS, timeout=30)

    print(f"\nDashboard: https://elevenlabs.io/app/agents/agents/{agent_id}")


if __name__ == "__main__":
    main()
