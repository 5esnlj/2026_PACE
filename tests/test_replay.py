"""replay 모드 인수 테스트: 시연 순서, 오류 응답, 초기화, 재시작, 저장 롤백."""
import json

import pytest

from backend import contracts
from backend.agents.roles import add_bugi
from backend.database import Database
from tests.helpers import ex

RESET = {"confirm": "RESET_DEMO", "run_mode": "replay"}


def check(name, resp, status=200):
    assert resp.status_code == status, resp.text
    contracts.check(name, resp.json())
    return resp.json()


def assert_error(resp, status, code):
    body = check("Error", resp, status)
    assert body["code"] == code


@pytest.fixture
def client(make_client):
    c = make_client("replay")
    check("ResetResponse", c.post("/api/demo/reset", json=RESET))
    return c


def evaluate(client):
    return check("EvaluateResponse", client.post("/api/evaluate", json=ex("EvaluateRequest")))


def chat3(client, evaluation_id):
    req = dict(ex("ChatRequest"), evaluation_id=evaluation_id)
    return check("ChatResponse", client.post("/api/chat", json=req))


def test_demo_sequence(client):
    dash = check("DashboardResponse", client.get("/api/dashboard?lesson=3"))
    assert len(dash["teams"]) == 4 and dash["total_chat_turns"] == 0
    assert dash["teams"][0]["status"] == "waiting" and dash["teams"][0]["scores"] is None
    assert dash["teams"][1]["status"] == "reviewing"

    view = check("TeamViewResponse", client.get("/api/teams/1?lesson=3"))
    assert view["evaluation"] is None and view["target"] is None and view["run_mode"] == "replay"
    assert view["outline"] == ex("EvaluateRequest")["outline"]

    evaluation = evaluate(client)
    assert evaluation["evaluation_id"] == 105  # 시드 평가가 102–104이므로 예시의 101과 다르다
    scores = evaluation["result"]["scores"]
    assert [scores[k] for k in ("validity", "reliability", "appropriateness", "fairness")] == [1, None, 1, 1]
    assert evaluation["result"]["feedback"][0]["path"] == "/rebuttal"

    assert chat3(client, 105)["reply"] == add_bugi(ex("ChatResponse")["reply"])

    dash = check("DashboardResponse", client.get("/api/dashboard?lesson=3"))
    assert dash["teams"][0]["status"] == "active" and dash["teams"][0]["chat_turns"] == 1
    assert dash["total_chat_turns"] == 1 and dash["teams"][0]["origin"] == "replay"
    detail = check("DetailResponse", client.get("/api/dashboard/1?lesson=3"))
    assert [m["role"] for m in detail["history"]] == ["user", "assistant"]

    view4 = check("TeamViewResponse", client.get("/api/teams/1?lesson=4"))
    assert view4["target"]["outline_id"] == 2 and view4["evaluation"] is None and view4["history"] == []

    replies = {}
    for name in ("ChatRequest_4", "ChatRequest_cross_examination", "ChatRequest_opponent_simulation"):
        req = ex(name)
        replies[req["mode"]] = check("ChatResponse", client.post("/api/chat", json=req))["reply"]
    assert len(set(replies.values())) == 3

    dash4 = check("DashboardResponse", client.get("/api/dashboard?lesson=4"))
    assert dash4["teams"][0]["chat_turns"] == 3 and dash4["teams"][0]["scores"] is None
    assert dash4["teams"][0]["status"] == "active" and dash4["teams"][1]["status"] == "waiting"
    detail4 = check("DetailResponse", client.get("/api/dashboard/1?lesson=4"))
    assert detail4["evaluation"] is None and len(detail4["history"]) == 6
    assert check("DashboardResponse", client.get("/api/dashboard?lesson=3"))["teams"][0]["chat_turns"] == 1
    assert check("TeamViewResponse", client.get("/api/teams/1?lesson=3"))["history"][0]["role"] == "user"


def test_replay_miss_stores_nothing(client):
    changed = ex("EvaluateRequest")
    changed["outline"]["claim"] = "다른 주장이다."
    assert_error(client.post("/api/evaluate", json=changed), 409, "REPLAY_MISS")
    assert check("TeamViewResponse", client.get("/api/teams/1?lesson=3"))["evaluation"] is None
    eid = evaluate(client)["evaluation_id"]
    other = dict(ex("ChatRequest"), evaluation_id=eid, message="다른 말")
    assert_error(client.post("/api/chat", json=other), 409, "REPLAY_MISS")
    assert check("DashboardResponse", client.get("/api/dashboard?lesson=3"))["total_chat_turns"] == 0


def test_rejects_invalid_input(client):
    eid = evaluate(client)["evaluation_id"]
    good = dict(ex("ChatRequest"), evaluation_id=eid)
    bad = [
        ("/api/chat", dict(good, lesson=5)),
        ("/api/chat", dict(good, extra=1)),
        ("/api/chat", dict(ex("ChatRequest_4"), evaluation_id=eid)),
        ("/api/chat", dict(ex("ChatRequest_4"), mode="counterargument")),
        ("/api/chat", dict(good, team_id=2)),
        ("/api/chat", dict(good, evaluation_id=102)),
        ("/api/evaluate", dict(ex("EvaluateRequest"), lesson=4)),
        ("/api/evaluate", dict(ex("EvaluateRequest"), team_id=2)),
        ("/api/demo/reset", {"confirm": "no", "run_mode": "replay"}),
    ]
    for url, body in bad:
        assert_error(client.post(url, json=body), 422, "INVALID_INPUT")
    unknown_source = ex("EvaluateRequest")
    unknown_source["outline"]["evidence"][0]["source_ids"] = ["S9"]
    assert_error(client.post("/api/evaluate", json=unknown_source), 422, "INVALID_INPUT")
    assert_error(client.post("/api/chat", content="not json"), 422, "INVALID_INPUT")
    for url in ("/api/teams/1", "/api/teams/1?lesson=5", "/api/teams/x?lesson=3", "/api/dashboard",
                "/api/dashboard?lesson=3&x=1", "/api/teams/2?lesson=3"):
        assert_error(client.get(url), 422, "INVALID_INPUT")
    assert_error(client.get("/api/dashboard/9?lesson=3"), 404, "NOT_FOUND")
    assert_error(client.get("/nope"), 404, "NOT_FOUND")
    assert_error(client.post("/api/chat", json=dict(good, evaluation_id=999)), 404, "NOT_FOUND")
    assert_error(client.post("/api/chat", json=dict(good, target_outline_id=1, lesson=4, mode="critical_reading",
                                                      evaluation_id=None)), 422, "INVALID_INPUT")
    not_public = dict(ex("ChatRequest_4"), target_outline_id=3)
    assert_error(client.post("/api/chat", json=not_public), 404, "NOT_FOUND")
    own = dict(ex("ChatRequest_4"), target_outline_id=1)
    assert_error(client.post("/api/chat", json=own), 404, "NOT_FOUND")


def test_stale_and_feedback_context(client):
    first = evaluate(client)["evaluation_id"]
    second = evaluate(client)["evaluation_id"]
    assert second > first
    old = dict(ex("ChatRequest"), evaluation_id=first)
    assert_error(client.post("/api/chat", json=old), 409, "STALE_CONTEXT")
    wrong_feedback = dict(ex("ChatRequest"), evaluation_id=second, feedback_id="F99")
    assert_error(client.post("/api/chat", json=wrong_feedback), 409, "STALE_CONTEXT")
    view = check("TeamViewResponse", client.get("/api/teams/1?lesson=3"))
    assert view["evaluation"]["evaluation_id"] == second


def test_reset_disabled_and_mode_switch(make_client):
    c = make_client("replay", reset=False)
    assert_error(c.post("/api/demo/reset", json=RESET), 403, "RESET_DISABLED")
    c2 = make_client("replay", db_name="b.db")
    body = check("ResetResponse", c2.post("/api/demo/reset", json={"confirm": "RESET_DEMO", "run_mode": "live"}))
    assert body["run_mode"] == "live"
    assert check("TeamViewResponse", c2.get("/api/teams/1?lesson=3"))["run_mode"] == "live"


def test_reset_repeats_and_restart_keeps_data(make_client, tmp_path):
    c = make_client("replay")
    for _ in range(2):
        check("ResetResponse", c.post("/api/demo/reset", json=RESET))
        eid = evaluate(c)["evaluation_id"]
        assert eid == 105  # 초기화 후 ID 발급이 처음부터 다시 시작된다
        chat3(c, eid)
    # 같은 DB 파일로 앱을 다시 시작하면 기존 활동이 남는다
    c2 = make_client("replay", db_name="t.db")
    dash = check("DashboardResponse", c2.get("/api/dashboard?lesson=3"))
    assert dash["total_chat_turns"] == 1 and dash["teams"][0]["status"] == "active"
    check("ResetResponse", c2.post("/api/demo/reset", json=RESET))
    dash = check("DashboardResponse", c2.get("/api/dashboard?lesson=3"))
    assert dash["total_chat_turns"] == 0 and dash["teams"][0]["scores"] is None
    assert [t["scores"] is not None for t in dash["teams"][1:]] == [True] * 3


def test_chat_pair_rolls_back_on_failure(client, monkeypatch):
    eid = evaluate(client)["evaluation_id"]
    calls = {"n": 0}
    original = Database._insert_message

    def flaky(c, values, role, text, origin, verdict=None):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("디스크 오류")
        return original(c, values, role, text, origin, verdict)

    monkeypatch.setattr(Database, "_insert_message", staticmethod(flaky))
    resp = client.post("/api/chat", json=dict(ex("ChatRequest"), evaluation_id=eid))
    assert resp.status_code == 500
    assert check("DashboardResponse", client.get("/api/dashboard?lesson=3"))["total_chat_turns"] == 0
    assert check("DetailResponse", client.get("/api/dashboard/1?lesson=3"))["history"] == []


def test_replay_plays_every_guide_conversation_and_keeps_verdicts_internal(client, tmp_path):
    """가이드 기반 대화 예시를 모두 재생한다. 내부 판정은 DB에만 저장되고 응답에는 나오지 않는다."""
    import sqlite3

    eid = evaluate(client)["evaluation_id"]
    verdicts = contracts.load_json("internal_verdicts.json")
    names = sorted(k for k in contracts.load_json("examples.json") if k.startswith("ChatRequest"))
    assert len(names) > 20
    for name in names:
        req = ex(name)
        if req["lesson"] == 3:
            req["evaluation_id"] = eid
        resp = client.post("/api/chat", json=req)
        body = check("ChatResponse", resp)
        assert set(body) == {"reply", "origin", "expression"}
        assert "verdict" not in resp.text and "재검토" not in resp.text and "타당" not in resp.text
        if req["mode"] != "opponent_simulation":
            assert body["reply"].rstrip(".?!").endswith("부기")
    with sqlite3.connect(tmp_path / "t.db") as db:
        stored = db.execute("SELECT role, verdict FROM messages ORDER BY id").fetchall()
        analysis = json.loads(db.execute("SELECT analysis_json FROM evaluations WHERE id = ?", (eid,)).fetchone()[0])
    assert [v for role, v in stored if role == "user"] == [verdicts["chat"].get(n) for n in names]
    assert all(v is None for role, v in stored if role == "assistant")
    assert analysis["verdicts"] == verdicts["evaluation"]
    detail = client.get("/api/dashboard/1?lesson=3").text
    assert "verdict" not in detail and "재검토" not in detail


def test_replay_makes_no_network_calls(make_client):
    def forbidden(request):
        raise AssertionError("replay는 외부 호출을 하면 안 된다")

    c = make_client("replay", llm=forbidden)
    c.post("/api/demo/reset", json=RESET)
    eid = evaluate(c)["evaluation_id"]
    chat3(c, eid)


def test_cors_allows_configured_origin_only(client):
    ok = client.get("/api/dashboard?lesson=3", headers={"Origin": "http://localhost:5173"})
    bad = client.get("/api/dashboard?lesson=3", headers={"Origin": "http://evil.test"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "access-control-allow-origin" not in bad.headers
