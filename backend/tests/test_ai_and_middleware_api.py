from types import SimpleNamespace

import pytest

pytest.importorskip("fastapi", reason="install requirements-dev.txt")
pytest.importorskip("pymysql", reason="install requirements-dev.txt")

from tests.conftest import create_calibrated_setup

API = "/api/v1"


class FakeModels:
    """Stands in for client.models; records calls and runs tools like the SDK would."""

    def __init__(self, answer="Sit back and raise your screen.", call_tools=None):
        self.answer = answer
        self.call_tools = call_tools
        self.calls = []

    def generate_content(self, model, contents, config=None):
        self.calls.append({"contents": contents, "config": config})
        if self.call_tools and config is not None:
            tools = {t.__name__: t for t in config.tools}
            self.tool_results = self.call_tools(tools)
        return SimpleNamespace(text=self.answer)


@pytest.fixture
def fake_gemini(monkeypatch):
    from app.ai import assistant, client, recommendations
    models = FakeModels()
    fake = SimpleNamespace(models=models)
    monkeypatch.setattr(client, "ai_configured", lambda: True)
    monkeypatch.setattr(assistant, "get_client", lambda: fake)
    monkeypatch.setattr(recommendations, "ai_configured", lambda: True)
    monkeypatch.setattr(recommendations, "get_client", lambda: fake)
    return models


def test_assistant_not_configured_is_503(alice):
    conversation = alice.post(f"{API}/assistant/conversations").json()["id"]
    r = alice.post(f"{API}/assistant/conversations/{conversation}/messages", json={"content": "How am I doing?"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "assistant_not_configured"


def test_assistant_saves_turn_and_sends_history(alice, fake_gemini):
    conversation = alice.post(f"{API}/assistant/conversations").json()["id"]
    url = f"{API}/assistant/conversations/{conversation}/messages"
    first = alice.post(url, json={"content": "Which issue happens most?"})
    assert first.status_code == 201 and [m["role"] for m in first.json()] == ["user", "model"]
    alice.post(url, json={"content": "And last week?"})
    sent = fake_gemini.calls[-1]["contents"]
    assert len(sent) == 3  # two earlier messages + the new question
    detail = alice.get(f"{API}/assistant/conversations/{conversation}").json()
    assert detail["title"] == "Which issue happens most?" and len(detail["messages"]) == 4


def test_tools_cannot_reach_another_users_setup(alice, bob, fake_gemini):
    alice_setup = create_calibrated_setup(alice)
    fake_gemini.call_tools = lambda tools: {
        "summary": tools["get_summary"](days=7, setup_id=alice_setup),
        "setups": tools["list_setups"](),
    }
    conversation = bob.post(f"{API}/assistant/conversations").json()["id"]
    bob.post(f"{API}/assistant/conversations/{conversation}/messages", json={"content": "Show setup data"})
    assert fake_gemini.tool_results["summary"] == {"error": "That setup was not found."}
    assert fake_gemini.tool_results["setups"] == {"setups": []}


def test_tool_signatures_have_no_user_parameter():
    import inspect
    from app.ai.tools import build_tools
    for tool in build_tools(user_id=1, tz="UTC"):
        assert "user_id" not in inspect.signature(tool).parameters, tool.__name__
        assert tool.__doc__, tool.__name__


def test_tip_without_data_does_not_call_gemini(alice, fake_gemini):
    r = alice.get(f"{API}/recommendations").json()
    assert r["source"] == "no_data" and fake_gemini.calls == []


def test_oversized_body_is_rejected(alice):
    r = alice.post(f"{API}/setups", json={"name": "x", "description": "y" * 20_000})
    assert r.status_code == 413


def test_cross_site_post_is_rejected(alice):
    r = alice.post(f"{API}/setups", json={"name": "Evil"}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "origin_not_allowed"


def test_security_headers_and_request_id(alice):
    r = alice.get(f"{API}/setups")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["cache-control"] == "no-store"
    assert len(r.headers["x-request-id"]) == 16


def test_no_endpoint_accepts_files(app):
    """Privacy rule: the API never takes multipart or binary uploads."""
    schema = app.openapi()
    for path, methods in schema["paths"].items():
        for method, op in methods.items():
            content = op.get("requestBody", {}).get("content", {})
            assert set(content) <= {"application/json"}, f"{method.upper()} {path} accepts {set(content)}"
