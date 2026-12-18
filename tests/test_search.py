"""외부 검색·원문 확인 테스트 (모의 HTTP 전송만 사용)."""
import asyncio
import json
from types import SimpleNamespace

import httpx

from backend.agents import roles
from backend.errors import ApiError
from backend.services.llm_client import LLMClient
from backend.services.search import SearchService
from tests.helpers import chat_reply, ex

PAGE = "<html><title>연남동 상권 보고서</title><body>야간 소음 민원은 2023년 120건이다.</body></html>"


def settings(**kw):
    base = dict(search_api_url="http://search.test/v1", search_api_key="sk", search_timeout=3,
                llm_base_url="http://llm.test/v1", llm_api_key="k", llm_model="m", llm_timeout=5)
    base.update(kw)
    return SimpleNamespace(**base)


def case_with(source):
    team = {"team_id": 1, "name": "A모둠", "region": "연남동", "topic": "도시화", "problem": "야간 소음",
            "stakeholders": ["주민", "상인"], "sources": [source]}
    outline = {"claim": "c", "evidence": [{"text": "민원은 120건이다.", "source_ids": [source["id"]]}], "reasons": ["r"],
               "counterargument": "x", "rebuttal": "y"}
    return team, outline


WEB = {"id": "S1", "kind": "web", "title": "연남동 소음 민원 현황", "url": "http://report.example/a",
       "excerpt": "보고서 발췌", "simulated": False}


def run(coro):
    return asyncio.run(coro)


def test_fetches_source_page_and_sends_no_student_text_to_search():
    queries = []

    def handler(req):
        if req.url.host == "search.test":
            queries.append(dict(req.url.params))
            return httpx.Response(200, json={"web": {"results": []}})
        return httpx.Response(200, text=PAGE, headers={"content-type": "text/html; charset=utf-8"})

    team, outline = case_with(WEB)
    hits = run(SearchService(settings(), httpx.MockTransport(handler)).hits_for(team, outline))
    assert hits[0]["url"] == WEB["url"] and "120건" in hits[0]["excerpt"] and not queries


def test_search_fallback_query_only_title_and_region_and_only_fetched_pages_count():
    seen = {}

    def handler(req):
        if req.url.host == "search.test":
            seen["q"] = req.url.params["q"]
            seen["auth"] = req.headers["x-subscription-token"]
            results = [{"url": "http://found.example/p", "description": "요약만 있음"},
                       {"url": "http://down.example/p"}]
            return httpx.Response(200, json={"web": {"results": results}})
        if req.url.host == "found.example":
            return httpx.Response(200, text=PAGE, headers={"content-type": "text/html"})
        return httpx.Response(404)

    team, outline = case_with(dict(WEB, url=None))
    hits = run(SearchService(settings(), httpx.MockTransport(handler)).hits_for(team, outline))
    assert seen["q"] == "연남동 소음 민원 현황 연남동" and seen["auth"] == "sk"
    assert [h["url"] for h in hits] == ["http://found.example/p"]


def test_blocks_private_hosts_redirects_and_binary():
    def handler(req):
        if req.url.host == "redir.example":
            return httpx.Response(302, headers={"location": "http://127.0.0.1/secret"})
        if req.url.host == "bin.example":
            return httpx.Response(200, content=b"x", headers={"content-type": "application/pdf"})
        return httpx.Response(200, text=PAGE)

    svc = SearchService(settings(search_api_url="", search_api_key=""), httpx.MockTransport(handler))
    assert run(svc.fetch("http://127.0.0.1/x")) is None
    assert run(svc.fetch("file:///etc/passwd")) is None
    assert run(svc.fetch("http://redir.example/x")) is None
    assert run(svc.fetch("http://bin.example/x")) is None
    assert run(svc.fetch("http://ok.example/x"))["url"] == "http://ok.example/x"


def test_simulated_and_field_sources_are_not_searched():
    called = []
    svc = SearchService(settings(), httpx.MockTransport(lambda r: called.append(r) or httpx.Response(200, text=PAGE)))
    for src in (dict(WEB, simulated=True), dict(WEB, kind="field")):
        team, outline = case_with(src)
        assert run(svc.hits_for(team, outline)) == []
    assert not called


def c_output(status, citations):
    return {"reliability": 1, "checks": [{"path": "/evidence/0/text", "status": status, "note": "확인", "citations": citations}]}


def run_c(output, hits, source=WEB):
    llm = LLMClient(settings(), httpx.MockTransport(lambda r: chat_reply(json.dumps(output, ensure_ascii=False))))
    team, outline = case_with(source)
    return run(roles.run_c(llm, {"team": team, "outline": outline}, ex("AOutput"), hits))


HIT = {"url": "http://report.example/a", "title": "t", "excerpt": "120건"}


def test_c_requires_fetched_citations_and_downgrades_unverified():
    verified = run_c(c_output("SUPPORTED", [HIT["url"]]), [HIT])
    assert verified["checks"][0]["status"] == "SUPPORTED"
    try:
        run_c(c_output("SUPPORTED", ["http://invented.example"]), [HIT])
        raise AssertionError("지어낸 URL이 통과함")
    except ApiError as e:
        assert e.code == "MODEL_FAILED"
    none = run_c(c_output("SUPPORTED", []), [])
    assert none["checks"][0]["status"] == "UNVERIFIABLE"


def test_c_simulated_source_forces_simulated_and_null_reliability():
    out = run_c(c_output("SUPPORTED", []), [], source=dict(WEB, simulated=True))
    assert out["checks"][0]["status"] == "SIMULATED" and out["reliability"] is None


def test_c_input_matches_contract_examples():
    assert ex("COutput")["checks"][0]["status"] == "SIMULATED"
