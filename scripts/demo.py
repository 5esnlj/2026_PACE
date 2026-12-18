"""실행 중인 서버에 시연 순서 1~7을 그대로 호출하고 기대값을 확인한다.

사용: python scripts/demo.py [--base http://127.0.0.1:8000] [--mode replay|live]
서버는 ALLOW_DEMO_RESET=true 로 실행해야 한다.
"""
import argparse
import json
import sys
from pathlib import Path

import httpx

EXAMPLES = json.loads((Path(__file__).resolve().parents[1] / "contracts" / "examples.json").read_text(encoding="utf-8"))


def payload(name):
    return json.loads(json.dumps(EXAMPLES[name]["payload"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--mode", default="replay", choices=["replay", "live"])
    args = ap.parse_args()
    http = httpx.Client(base_url=args.base, timeout=90)

    def call(method, url, **kw):
        try:
            r = http.request(method, url, **kw)
        except httpx.ConnectError:
            sys.exit(f"서버({args.base})에 연결할 수 없습니다. 다른 터미널에서 먼저 서버를 실행하세요:\n"
                     '  $env:ALLOW_DEMO_RESET="true"\n'
                     "  .\\.venv\\Scripts\\python.exe -m uvicorn backend.main:app --port 8000")
        if r.status_code != 200:
            sys.exit(f"FAIL {method} {url} -> {r.status_code} {r.text}")
        return r.json()

    def step(n, text):
        print(f"[{n}] {text}")

    step(0, "데모 초기화")
    call("POST", "/api/demo/reset", json={"confirm": "RESET_DEMO", "run_mode": args.mode})
    step(1, "교사 대시보드 (3차시)")
    dash = call("GET", "/api/dashboard", params={"lesson": 3})
    assert dash["total_chat_turns"] == 0 and dash["teams"][0]["status"] == "waiting"
    step(2, "A모둠 개요 평가")
    ev = call("POST", "/api/evaluate", json=payload("EvaluateRequest"))
    scores = ev["result"]["scores"]
    print("    scores:", scores, "| origin:", ev["origin"])
    if args.mode == "replay":
        assert [scores[k] for k in ("validity", "reliability", "appropriateness", "fairness")] == [1, None, 1, 1]
    step(3, "3차시 반론 대화")
    req = dict(payload("ChatRequest"), evaluation_id=ev["evaluation_id"])
    print("    F:", call("POST", "/api/chat", json=req)["reply"])
    step(4, "교사 대시보드 갱신")
    dash = call("GET", "/api/dashboard", params={"lesson": 3})
    assert dash["teams"][0]["status"] == "active" and dash["teams"][0]["chat_turns"] == 1
    call("GET", "/api/dashboard/1", params={"lesson": 3})
    step(5, "4차시 비판적 읽기·교차질문·상대 입장 시뮬레이션")
    for name in ("ChatRequest_4", "ChatRequest_cross_examination", "ChatRequest_opponent_simulation"):
        r = call("POST", "/api/chat", json=payload(name))
        print(f"    {payload(name)['mode']}: {r['reply'][:60]}")
    step(6, "4차시 교사 대시보드")
    dash4 = call("GET", "/api/dashboard", params={"lesson": 4})
    assert dash4["teams"][0]["chat_turns"] == 3
    step(7, "3차시 기록이 4차시와 섞이지 않음")
    assert call("GET", "/api/dashboard", params={"lesson": 3})["teams"][0]["chat_turns"] == 1
    print("OK: 시연 순서 완료")


if __name__ == "__main__":
    main()
