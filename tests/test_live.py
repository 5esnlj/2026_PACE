"""live 모드(모의 LLM·모의 검색) 테스트. 실제 외부 호출은 하지 않는다."""
import json

import httpx
import pytest

from backend import contracts
from backend.agents.roles import add_bugi, strip_echo
from tests.helpers import chat_reply, ex
from tests.test_replay import assert_error, check

RESET_LIVE = {"confirm": "RESET_DEMO", "run_mode": "live"}


@pytest.fixture
def live(make_client, mock_llm):
    c = make_client("live", llm=mock_llm)
    c.post("/api/demo/reset", json=RESET_LIVE)
    return c, mock_llm


def test_evaluate_runs_a_then_parallel_bcd_then_e(live):
    client, llm = live
    body = check("EvaluateResponse", client.post("/api/evaluate", json=ex("EvaluateRequest")))
    assert body["origin"] == "live" and llm.count == 5
    order = [a for kind, a in llm.events if kind == "start"]
    assert order[0] == "A" and order[-1] == "E" and set(order[1:4]) == {"B", "C", "D"}
    ends = {a: i for i, (k, a) in enumerate(llm.events) if k == "end"}
    starts = {a: i for i, (k, a) in enumerate(llm.events) if k == "start"}
    assert ends["A"] < min(starts[x] for x in "BCD")
    assert max(starts[x] for x in "BCD") < min(ends[x] for x in "BCD")  # 병렬 실행
    assert ends["E"] > max(ends[x] for x in "BCD")
    assert body["result"]["scores"] == ex("EOutput")["scores"]


def test_scores_are_copied_from_b_c_d_not_e(live):
    client, llm = live
    wrong = ex("EOutput")
    wrong["scores"] = {"validity": 2, "reliability": 2, "appropriateness": 2, "fairness": 2}
    llm.overrides["E"] = lambda p: wrong
    body = check("EvaluateResponse", client.post("/api/evaluate", json=ex("EvaluateRequest")))
    assert body["result"]["scores"] == {"validity": 1, "reliability": None, "appropriateness": 1, "fairness": 1}


def test_chat_calls_mode_agent_then_g_and_contexts_stay_separate(live):
    client, llm = live
    eid = check("EvaluateResponse", client.post("/api/evaluate", json=ex("EvaluateRequest")))["evaluation_id"]
    before = llm.count
    r = check("ChatResponse", client.post("/api/chat", json=dict(ex("ChatRequest"), evaluation_id=eid)))
    assert r["origin"] == "live" and r["reply"].startswith("[F:3:counterargument:h0]")
    assert llm.count == before + 2 and [a for a, _ in llm.calls[-2:]] == ["F", "G"]
    assert r["expression"] == "curious" and len(llm.calls[-1][1]["messages"]) == 2
    r = check("ChatResponse", client.post("/api/chat", json=dict(ex("ChatRequest"), evaluation_id=eid, message="두 번째")))
    assert "h2" in r["reply"]  # 방금 저장된 3차시 대화 한 쌍만 이력으로 전달된다
    for name, agent in (("ChatRequest_4", "H"), ("ChatRequest_cross_examination", "I"),
                        ("ChatRequest_opponent_simulation", "J")):
        req = ex(name)
        reply = check("ChatResponse", client.post("/api/chat", json=req))["reply"]
        assert f"[{agent}:4:{req['mode']}:h0]" in reply  # 3차시와 다른 모드의 대화가 섞이지 않는다
        assert llm.calls[-2][0] == agent
        assert reply.endswith(", 부기.") == (agent != "J")  # 상대 모둠 역할(J)은 거부기 말투를 쓰지 않는다
    payload = [p for a, p in llm.calls if a == "J"][-1]
    assert set(payload) == {"request", "target", "history"}
    assert "evaluation" not in json.dumps(payload) and "analysis" not in json.dumps(payload)
    again = check("ChatResponse", client.post("/api/chat", json=ex("ChatRequest_4")))["reply"]
    assert "h2" in again


def test_teacher_dashboard_reads_db_only(live):
    client, llm = live
    eid = check("EvaluateResponse", client.post("/api/evaluate", json=ex("EvaluateRequest")))["evaluation_id"]
    client.post("/api/chat", json=dict(ex("ChatRequest"), evaluation_id=eid))
    calls = llm.count
    for url in ("/api/dashboard?lesson=3", "/api/dashboard/1?lesson=3", "/api/dashboard?lesson=4",
                "/api/dashboard/1?lesson=4"):
        assert client.get(url).status_code == 200
    assert llm.count == calls
    assert check("DashboardResponse", client.get("/api/dashboard?lesson=3"))["teams"][0]["origin"] == "live"


def test_revision_shows_latest_evaluation_and_keeps_old_chat(live):
    client, llm = live
    first = check("EvaluateResponse", client.post("/api/evaluate", json=ex("EvaluateRequest")))
    client.post("/api/chat", json=dict(ex("ChatRequest"), evaluation_id=first["evaluation_id"]))
    revised = ex("EvaluateRequest")
    revised["outline"]["claim"] = "오후 11시 이후 야외 좌석을 제한하자."
    second = check("EvaluateResponse", client.post("/api/evaluate", json=revised))
    assert second["outline_id"] != first["outline_id"]
    view = check("TeamViewResponse", client.get("/api/teams/1?lesson=3"))
    assert view["evaluation"]["evaluation_id"] == second["evaluation_id"]
    assert view["outline"]["claim"].startswith("오후 11시") and view["history"] == []
    detail = check("DetailResponse", client.get("/api/dashboard/1?lesson=3"))
    assert len(detail["history"]) == 2  # 이전 평가에 연결된 대화도 교사 상세에는 남는다
    stale = dict(ex("ChatRequest"), evaluation_id=first["evaluation_id"])
    assert_error(client.post("/api/chat", json=stale), 409, "STALE_CONTEXT")


def test_failed_evaluation_keeps_last_good_state(live):
    client, llm = live
    llm.overrides["B"] = lambda p: {"validity": 3, "appropriateness": 1, "findings": []}
    assert_error(client.post("/api/evaluate", json=ex("EvaluateRequest")), 502, "MODEL_FAILED")
    assert check("TeamViewResponse", client.get("/api/teams/1?lesson=3"))["evaluation"] is None
    assert [a for a, _ in llm.calls].count("B") == 2  # 재시도는 1회뿐


def test_invalid_json_retries_once_then_recovers_or_fails(live):
    client, llm = live
    llm.fail_times["A"] = 1
    check("EvaluateResponse", client.post("/api/evaluate", json=ex("EvaluateRequest")))
    llm.fail_times["F"] = 2
    eid = check("TeamViewResponse", client.get("/api/teams/1?lesson=3"))["evaluation"]["evaluation_id"]
    assert_error(client.post("/api/chat", json=dict(ex("ChatRequest"), evaluation_id=eid)), 502, "MODEL_FAILED")
    assert check("DashboardResponse", client.get("/api/dashboard?lesson=3"))["total_chat_turns"] == 0


def test_server_rejects_bad_model_output(live):
    client, llm = live
    bad = ex("EOutput")
    bad["feedback"][0]["path"] = "/evidence/7/text"
    llm.overrides["E"] = lambda p: bad
    assert_error(client.post("/api/evaluate", json=ex("EvaluateRequest")), 502, "MODEL_FAILED")
    dup = ex("EOutput")
    dup["feedback"] = dup["feedback"] * 2
    llm.overrides["E"] = lambda p: dup
    assert_error(client.post("/api/evaluate", json=ex("EvaluateRequest")), 502, "MODEL_FAILED")


def test_timeout_and_missing_key_fail_without_replay_fallback(make_client):
    def slow(request):
        raise httpx.ReadTimeout("timeout", request=request)

    c = make_client("live", llm=slow)
    c.post("/api/demo/reset", json=RESET_LIVE)
    assert_error(c.post("/api/evaluate", json=ex("EvaluateRequest")), 502, "MODEL_FAILED")

    nokey = make_client("live", db_name="nokey.db", llm=None)
    nokey.app.state.ctx.settings.llm_api_key = ""
    nokey.post("/api/demo/reset", json=RESET_LIVE)
    assert_error(nokey.post("/api/evaluate", json=ex("EvaluateRequest")), 502, "MODEL_FAILED")
    assert check("TeamViewResponse", nokey.get("/api/teams/1?lesson=3"))["evaluation"] is None


def test_reset_discards_in_flight_result(live):
    import asyncio

    client, llm = live
    ctx = client.app.state.ctx

    async def scenario():
        from backend.services import orchestrator

        task = asyncio.create_task(orchestrator.evaluate(ctx, ex("EvaluateRequest")))
        await asyncio.sleep(0.02)
        ctx.db.reset()
        ctx.generation += 1
        return await asyncio.gather(task, return_exceptions=True)

    result = asyncio.run(scenario())[0]
    assert getattr(result, "code", None) == "STALE_CONTEXT"
    assert check("TeamViewResponse", client.get("/api/teams/1?lesson=3"))["evaluation"] is None


def test_sequential_requests_for_same_team(live):
    client, llm = live
    import asyncio

    from backend.services import orchestrator

    ctx = client.app.state.ctx

    async def scenario():
        return await asyncio.gather(*[orchestrator.evaluate(ctx, ex("EvaluateRequest")) for _ in range(2)])

    a, b = asyncio.run(scenario())
    starts = [x for k, x in llm.events if k == "start"]
    assert starts[:5] == ["A", *starts[1:4], "E"] and starts[5] == "A"  # 첫 평가가 끝난 뒤 다음 평가 시작
    assert b["evaluation_id"] == a["evaluation_id"] + 1


def test_live_works_with_all_agent_inputs_valid_contracts(live):
    client, llm = live
    client.post("/api/evaluate", json=ex("EvaluateRequest"))
    for agent, payload in llm.calls:
        contracts.check(agent + "Input", payload)


def test_expression_agent_failure_falls_back_without_breaking_chat(live):
    client, llm = live
    eid = check("EvaluateResponse", client.post("/api/evaluate", json=ex("EvaluateRequest")))["evaluation_id"]
    llm.overrides["G"] = lambda payload: {"expression": "confused"}
    r = check("ChatResponse", client.post("/api/chat", json=dict(ex("ChatRequest"), evaluation_id=eid)))
    assert r["expression"] in ("neutral", "happy", "angry", "sad", "curious", "proud", "shocked")


def test_f_reply_that_echoes_student_message_is_trimmed(live):
    client, llm = live
    eid = check("EvaluateResponse", client.post("/api/evaluate", json=ex("EvaluateRequest")))["evaluation_id"]
    msg = "그냥 우리 말이 맞아!"
    llm.overrides["F"] = lambda p: {"reply": msg + " 답답할 수 있지. 상대는 뭐라고 물을까?"}
    r = check("ChatResponse", client.post("/api/chat", json=dict(ex("ChatRequest"), evaluation_id=eid, message=msg)))
    assert r["reply"] == "답답할 수 있지. 상대는 뭐라고 물을까, 부기?"


def test_f_retries_once_when_reply_repeats_previous_question(live):
    client, llm = live
    eid = check("EvaluateResponse", client.post("/api/evaluate", json=ex("EvaluateRequest")))["evaluation_id"]
    same = "그 설문 20명이 주민 전체를 대표할 수 있을까?"
    replies = iter([same, same, "그럼 어디서 100명을 고르면 좋을까?"])
    llm.overrides["F"] = lambda p: {"reply": next(replies)}
    req = dict(ex("ChatRequest"), evaluation_id=eid)
    assert check("ChatResponse", client.post("/api/chat", json=req))["reply"] == "그 설문 20명이 주민 전체를 대표할 수 있을까, 부기?"
    r = check("ChatResponse", client.post("/api/chat", json=dict(req, message="100명이면 돼?")))
    assert r["reply"] == "그럼 어디서 100명을 고르면 좋을까, 부기?"


def test_f_rewrites_with_rejected_reply_when_repeating_twice(live):
    client, llm = live
    eid = check("EvaluateResponse", client.post("/api/evaluate", json=ex("EvaluateRequest")))["evaluation_id"]
    same = "그 설문 20명이 주민 전체를 대표할 수 있을까?"
    replies = iter([same, same, same, "누가 그렇게 말했는지부터 대."])
    llm.overrides["F"] = lambda p: {"reply": next(replies)}
    req = dict(ex("ChatRequest"), evaluation_id=eid)
    client.post("/api/chat", json=req)
    r = check("ChatResponse", client.post("/api/chat", json=dict(req, message="실내로 들어가겠지?")))
    assert r["reply"] == "누가 그렇게 말했는지부터 대, 부기."
    assert "## 다시 쓰기" in [s for a, s in llm.systems if a == "F"][-1]


def test_add_bugi_ending():
    assert add_bugi("근거가 부족해.") == "근거가 부족해, 부기."
    assert add_bugi("다시 생각해 볼래?") == "다시 생각해 볼래, 부기?"
    assert add_bugi("이미 붙였어, 부기!") == "이미 붙였어, 부기!"
    assert add_bugi("마침표 없음") == "마침표 없음, 부기."
    assert add_bugi("느낌이야, 부기. 근거를 대, 부기.") == "느낌이야. 근거를 대, 부기."
    assert add_bugi("나는 거부기. 근거를 대.") == "나는 거부기. 근거를 대, 부기."


def test_strip_echo_drops_quoted_lead_sentence():
    msg = "주차 문제만 있는데 대여 자체를 막으니까?"
    assert strip_echo(msg + "'라고 짚은 건 맞아. 근거를 대.", msg) == "근거를 대."
    assert strip_echo(msg + " 근거가 없어.", msg) == "근거가 없어."


def test_repeated_questions_push_next_reply_to_a_judgment(live):
    client, llm = live
    eid = check("EvaluateResponse", client.post("/api/evaluate", json=ex("EvaluateRequest")))["evaluation_id"]
    replies = iter(["몇 명에게 물었어?", "어디서 골랐어?", "그럼 근거 칸에 표본을 밝혀야 해.", "있었어, 없었어?"])
    llm.overrides["F"] = lambda p: {"reply": next(replies)}
    req = dict(ex("ChatRequest"), evaluation_id=eid)
    for msg in ("20명", "동네에서", "그럼 어떻게 해?", "모르겠어"):
        client.post("/api/chat", json=dict(req, message=msg))
    systems = [s for a, s in llm.systems if a == "F"]
    assert "질문하지 말고" not in systems[1] and "질문하지 말고" in systems[2]
    assert "이번 답변 지시" in systems[3] and "이번 답변 지시" not in systems[2]
    assert "깐깐하고 까칠한" in systems[0]

def _db(client):
    return client.app.state.ctx.db


def test_e_verdicts_are_stored_sorted_and_hidden(live):
    client, llm = live

    def with_verdicts(p):
        out = ex("EOutput")
        for f, v in zip(out["feedback"], ("보완", "재검토", "타당")):
            f["verdict"] = v
        return out

    llm.overrides["E"] = with_verdicts
    resp = client.post("/api/evaluate", json=ex("EvaluateRequest"))
    body = check("EvaluateResponse", resp)
    assert "verdict" not in resp.text
    ids = [f["feedback_id"] for f in ex("EOutput")["feedback"]]
    assert body["result"]["feedback"][0]["feedback_id"] == ids[1]  # 재검토가 맨 앞
    assert _db(client).evaluation_verdicts(body["evaluation_id"]) == dict(zip(ids, ("보완", "재검토", "타당")))


def test_chat_verdict_is_stored_hidden_and_fed_back_as_hint(live):
    client, llm = live
    eid = check("EvaluateResponse", client.post("/api/evaluate", json=ex("EvaluateRequest")))["evaluation_id"]
    replies = iter([{"verdict": "보완", "reply": "근거가 부족해."}, {"verdict": "엉뚱함", "reply": "다시 대 봐."}])
    llm.overrides["F"] = lambda p: next(replies)
    req = dict(ex("ChatRequest"), evaluation_id=eid)
    first = client.post("/api/chat", json=req)
    check("ChatResponse", first)
    assert "verdict" not in first.text and "보완" not in first.text
    client.post("/api/chat", json=dict(req, message="그럼 조사 결과를 더 넣을게"))
    rows = _db(client).recent_verdicts(1, 3, evaluation_id=eid, feedback_id=req["feedback_id"])
    assert rows == ["보완", None]  # 알 수 없는 판정은 저장하지 않는다
    systems = [s for a, s in llm.systems if a == "F"]
    assert "학생의 최근 답변 판정" not in systems[0]
    assert "학생의 최근 답변 판정(오래된 순): 보완" in systems[1]


def test_message_rules_for_write_request_and_h_answer_request():
    from backend.agents.roles import _context_hint
    assert "대신 써 달라고" in _context_hint([], "재반박 문장 좀 써줘")
    assert "대신 찾아 주지 말고" in _context_hint([], "틀린 데 알려줘", "H")
    assert "대신 찾아 주지 말고" not in _context_hint([], "틀린 데 알려줘", "F")
    assert _context_hint([], "재반박 써줘", "J") == ""
    stuck = [{"role": "user", "content": "모르겠어"}, {"role": "assistant", "content": "좁혀 봐, 부기."}]
    assert "근거 하나로 좁혀" in _context_hint(stuck, "잘 모르겠어", "H")
    assert "선생님" in _context_hint(stuck * 2, "모르겠어")
