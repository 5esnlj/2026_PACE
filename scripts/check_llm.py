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
        f = await roles.run_f(llm, {"request": ex("ChatRequest"), "target": None, "history": []})
        print("[F]", f)
    await llm.close()
    print("OK")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    asyncio.run(main(ap.parse_args().all))
