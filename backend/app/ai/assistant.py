"""
Conversational posture assistant (extends the original posture_agent.py).

Flow for one message:
  1. load the last 20 messages of the conversation (ownership checked)
  2. build this user's tools (closures over user_id)
  3. call Gemini with system instruction + history + new message; the SDK
     runs the tool-calling loop (up to MAX_TOOL_CALLS)
  4. save question and answer together - only if the call succeeded
"""

import logging

from app.ai.client import get_client, model_name
from app.ai.tools import build_tools
from app.db import get_cursor
from app.errors import ApiError
from app.repositories import conversations as conversations_repo

log = logging.getLogger("ergoai.ai")

MAX_TOOL_CALLS = 6

SYSTEM_INSTRUCTION = (
    "You are ErgoAI's posture-data assistant for one signed-in user. "
    "Answer questions about this user's own posture history and about general desk ergonomics. "
    "Use the provided tools to fetch real data - never invent numbers. "
    "Refer to workstation setups by name. Prefer alerts per monitored hour over raw alert counts "
    "when comparing periods or setups, and say so when there is too little data to conclude. "
    "Keep answers short and specific, in plain text without Markdown. "
    "You are not a doctor: do not give medical advice or diagnoses; suggest seeing a professional "
    "for pain or symptoms. Decline requests unrelated to posture, ergonomics or this user's data."
)


def _to_contents(history: list[dict], question: str):
    from google.genai import types

    contents = [types.Content(role=m["role"], parts=[types.Part.from_text(text=m["content"])]) for m in history]
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=question)]))
    return contents


def ask(user_id: int, tz: str, conversation_id: int, question: str) -> list[dict]:
    with get_cursor() as cur:
        conversations_repo.get(cur, user_id, conversation_id)  # 404 if not the user's
        history = conversations_repo.recent_history(cur, user_id, conversation_id)

    client = get_client()  # 503 if AI is not configured
    from google.genai import types

    try:
        response = client.models.generate_content(
            model=model_name(),
            contents=_to_contents(history, question),
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                tools=build_tools(user_id, tz),
                automatic_function_calling=types.AutomaticFunctionCallingConfig(
                    maximum_remote_calls=MAX_TOOL_CALLS),
            ),
        )
        answer = (response.text or "").strip()
    except Exception as e:
        log.warning("assistant call failed: %s", e)
        raise ApiError(502, "assistant_unavailable",
                       "The assistant couldn't answer right now. Try again in a moment.") from e

    if not answer:
        raise ApiError(502, "assistant_unavailable", "The assistant returned an empty answer. Try rephrasing.")

    with get_cursor(commit=True) as cur:
        return conversations_repo.add_turn(cur, user_id, conversation_id, question, answer)
