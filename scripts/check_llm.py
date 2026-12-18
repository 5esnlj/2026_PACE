"""LLM(Solar 등 OpenAI 호환 API) 연결 점검. 서버 없이 .env/환경변수만으로 실행한다.

사용: python scripts/check_llm.py            # 1) 단순 JSON 호출  2) 에이전트 A 실제 호출
      python scripts/check_llm.py --all      # 6개 에이전트 전체(평가 파이프라인 + F 대화)
"""
import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.config import Settings  # noqa: E402
from backend.database import Database  # noqa: E402
from backend.services.llm_client import LLMClient  # noqa: E402
from backend.agents import roles  # noqa: E402
from tests.helpers import ex  # noqa: E402


async def main(run_all):
    s = Settings.from_env()
    print(f"base={s.llm_base_url} model={s.llm_model} key={'설정됨' if s.llm_api_key else '없음'}")
    llm = LLMClient(s)
    if not llm.configured:
        sys.exit("LLM_BASE_URL / LLM_MODEL / LLM_API_KEY 를 설정하세요 (.env 또는 환경변수).")
    raw = await llm._chat("JSON만 출력한다.", '{"ok": true} 와 같은 JSON 객체를 그대로 출력하라.')
    print("[ping]", raw[:120])

    import tempfile
    db = Database(Path(tempfile.mkdtemp()) / "check.db")
    db.init()
    case = {"team": db.get_team(1), "outline": ex("EvaluateRequest")["outline"]}
    a = await roles.run_a(llm, case)
    print("[A] OK", list(a))
    if run_all:
        b, d = await asyncio.gather(roles.run_b(llm, case, a), roles.run_d(llm, case, a))
        c = await roles.run_c(llm, case, a, [])
        e = await roles.run_e(llm, case, a, b, c, d)
        print("[B,C,D,E] OK scores:", e["scores"])
        focus = next(f for f in e["feedback"] if f["feedback_id"] == ex("ChatRequest")["feedback_id"]) \
            if any(f["feedback_id"] == ex("ChatRequest")["feedback_id"] for f in e["feedback"]) else e["feedback"][0]
        req3 = dict(ex("ChatRequest"), feedback_id=focus["feedback_id"])
        f3 = await roles.run_f(llm, {"request": req3, "outline": case["outline"], "focus": focus, "history": []})
        print("[F 3차시]", f3)
        req4 = ex("ChatRequest_4")
        target = {"outline_id": 2, "team_id": 2, "outline": db.get_outline(2)["outline"]}
        f4 = await roles.run_f(llm, {"request": req4, "target": target, "history": []})
        print("[F 4차시]", f4)
        msgs = [{"role": "user", "content": req3["message"], "origin": "live"},
                {"role": "assistant", "content": f3, "origin": "live"}]
        print("[G 표정]", await roles.run_g(llm, msgs))
    await llm.close()
    print("OK")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    asyncio.run(main(ap.parse_args().all))
