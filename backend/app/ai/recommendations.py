"""
Short ergonomic tips from Gemini, based only on AGGREGATED numbers - never
video, landmarks, exact angles or timestamps. Ported from the original
ai_recommendations.py; the prompt wording and fallback text are kept, with
monitored time and setup context added.
"""

import logging

from app.ai.client import ai_configured, get_client, model_name
from app.db import get_cursor
from app.repositories import analytics as analytics_repo
from app.repositories import recommendations as recommendations_repo
from app.services import analytics

log = logging.getLogger("ergoai.ai")

PERIOD_DAYS = 7

FALLBACK = (
    "We couldn't generate a personalized recommendation right now. "
    "In general: take a short break every 30-45 minutes, keep your "
    "screen at eye level, and periodically check that your "
    "shoulders are relaxed and not hunched forward."
)
NO_MONITORING = "No monitoring recorded in the last week. Start a session to get personalised tips."
NO_ALERTS = "No posture violations recorded in the last week - great job! Keep up the good habits."


def _setup_context(cur, user_id: int, tz: str) -> str:
    """One line naming the best and worst setup by alerts per hour, if there are two or more."""
    names = analytics_repo.setup_names(cur, user_id)
    if len(names) < 2:
        return ""
    ids = list(names)[:6]
    result = analytics.compare(cur, user_id, tz, PERIOD_DAYS, ids)
    rated = [s for s in result["setups"] if s["alerts_per_hour"] is not None]
    if len(rated) < 2:
        return ""
    best = min(rated, key=lambda s: s["alerts_per_hour"])
    worst = max(rated, key=lambda s: s["alerts_per_hour"])
    return (f"- Best workstation setup: \"{best['name']}\" ({best['alerts_per_hour']} alerts per hour); "
            f"worst: \"{worst['name']}\" ({worst['alerts_per_hour']} alerts per hour)\n")


def build_prompt(summary: dict, setup_name: str | None, setup_line: str) -> str:
    issues = summary["by_issue"]
    scope = f'the workstation setup "{setup_name}"' if setup_name else "all of the user's workstation setups"
    rate = summary["alerts_per_hour"]
    rate_text = f"{rate} alerts per monitored hour" if rate is not None else "too little monitoring for a rate"
    return f"""Over the last {PERIOD_DAYS} days, a posture-monitoring system recorded these alert counts for {scope}:
- Shoulder tilt / uneven shoulders: {issues['shoulder']}
- Head tilt: {issues['head']}
- Forward head / neck strain: {issues['neck']}
- Total alerts: {summary['alerts']}
- Monitored time: {summary['monitored_hours']} hours ({rate_text})
{setup_line}
Write a short (under 120 words), friendly, encouraging set of ergonomic
recommendations based on this data. Focus on practical desk-setup and
habit tips relevant to whichever measurement had the most alerts. Do
not give medical advice or diagnose any condition - this is general
ergonomic guidance only.

Output plain text only, no Markdown formatting: no asterisks, no bold,
no bullet symbols, no headings. Use plain sentences and, if you need a
list, write it as short lines starting with a hyphen."""


def get_tip(user_id: int, tz: str, setup_id: int | None, force_refresh: bool = False) -> dict:
    with get_cursor() as cur:
        if not force_refresh:
            cached = recommendations_repo.find_cached(cur, user_id, setup_id)
            if cached:
                return {"content": cached["content"], "generated_at": cached["created_at"],
                        "setup_id": setup_id, "source": "gemini", "cached": True}

        summary = analytics.summary(cur, user_id, tz, PERIOD_DAYS, setup_id)  # 404s a foreign setup_id
        setup_name = None
        if setup_id is not None:
            setup_name = analytics_repo.setup_names(cur, user_id, [setup_id]).get(setup_id)
        setup_line = _setup_context(cur, user_id, tz) if setup_id is None else ""

    if summary["monitored_hours"] == 0 and summary["alerts"] == 0:
        return {"content": NO_MONITORING, "generated_at": None, "setup_id": setup_id,
                "source": "no_data", "cached": False}
    if summary["alerts"] == 0:
        return {"content": NO_ALERTS, "generated_at": None, "setup_id": setup_id,
                "source": "no_data", "cached": False}
    if not ai_configured():
        return {"content": FALLBACK, "generated_at": None, "setup_id": setup_id,
                "source": "fallback", "cached": False}

    # The network call happens with no database connection held open.
    try:
        response = get_client().models.generate_content(
            model=model_name(), contents=build_prompt(summary, setup_name, setup_line))
        content = (response.text or "").strip()
        if not content:
            raise ValueError("empty response")
    except Exception as e:  # any Gemini/network failure degrades to the fallback
        log.warning("Gemini tip failed: %s", e)
        return {"content": FALLBACK, "generated_at": None, "setup_id": setup_id,
                "source": "fallback", "cached": False}

    with get_cursor(commit=True) as cur:
        recommendations_repo.save(cur, user_id, setup_id, content, model_name(), PERIOD_DAYS)
        cached = recommendations_repo.find_cached(cur, user_id, setup_id)
    return {"content": content, "generated_at": cached["created_at"] if cached else None,
            "setup_id": setup_id, "source": "gemini", "cached": False}
