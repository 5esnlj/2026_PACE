"""A–F 에이전트. 각 함수는 프롬프트 파일 + 입력 계약 + 출력 계약으로 공통 LLM 호출을 감싼다."""
from functools import lru_cache
from pathlib import Path

from .. import contracts
from ..services.llm_client import LLMClient

PROMPT_DIR = Path(__file__).resolve().parent.parent / "prompts"
VERIFIED = ("SUPPORTED", "PARTIAL", "CONTRADICTED")


@lru_cache(maxsize=None)
def prompt(name: str) -> str:
    return (PROMPT_DIR / f"{name}.md").read_text(encoding="utf8")


def _require_paths(outline: dict, paths) -> None:
    for p in paths:
        if not contracts.path_exists(outline, p):
            raise ValueError(f"개요에 없는 path: {p}")


async def run_a(llm: LLMClient, case: dict) -> dict:
    outline, valid_ids = case["outline"], contracts.source_ids_of(case["team"])

    def check(out):
        _require_paths(outline, out["missing"] + [c["path"] for c in out["checks"]])
        for c in out["checks"]:
            if not set(c["source_ids"]) <= valid_ids:
                raise ValueError("모둠 자료에 없는 source_id")

    return await llm.call("A", prompt("a_structure"), case, "AInput", "AOutput", check)


async def run_b(llm: LLMClient, case: dict, parsed: dict) -> dict:
    check = lambda out: _require_paths(case["outline"], [f["path"] for f in out["findings"]])
    return await llm.call("B", prompt("b_logic"), {"context": case, "parsed": parsed}, "BInput", "BOutput", check)


async def run_c(llm: LLMClient, case: dict, parsed: dict, hits: list) -> dict:
    urls = {h["url"] for h in hits}

    def check(out):
        _require_paths(case["outline"], [c["path"] for c in out["checks"]])
        for c in out["checks"]:
            if not set(c["citations"]) <= urls:
                raise ValueError("확인하지 않은 URL을 인용함")

    out = await llm.call("C", prompt("c_verification"), {"context": case, "parsed": parsed, "hits": hits},
                         "CInput", "COutput", check)
    return _finalize_c(out, case)


def _finalize_c(out: dict, case: dict) -> dict:
    """서버 규칙: 가상 자료, 출처 누락, 원문 미확인을 모델 판단보다 우선한다."""
    sources = {s["id"]: s for s in case["team"]["sources"]}
    evidence = case["outline"]["evidence"]
    for chk in out["checks"]:
        parts = chk["path"].strip("/").split("/")
        if parts[0] != "evidence" or len(parts) < 2:
            continue
        used = [sources[i] for i in evidence[int(parts[1])]["source_ids"] if i in sources]
        if not used:
            chk.update(status="MISSING_SOURCE", citations=[])
        elif all(s["simulated"] for s in used):
            chk.update(status="SIMULATED", citations=[])
        elif chk["status"] in VERIFIED and not chk["citations"] and any(s["kind"] != "field" for s in used):
            chk.update(status="UNVERIFIABLE", note="원문을 확인하지 못해 검증하지 못했다.")
    referenced = [sources[i] for ev in evidence for i in ev["source_ids"] if i in sources]
    if referenced and all(s["simulated"] for s in referenced):
        out["reliability"] = None
    return out


async def run_d(llm: LLMClient, case: dict, parsed: dict) -> dict:
    check = lambda out: _require_paths(case["outline"], [f["path"] for f in out["findings"]])
    return await llm.call("D", prompt("d_perspective"), {"context": case, "parsed": parsed}, "DInput", "DOutput", check)


async def run_e(llm: LLMClient, case: dict, parsed: dict, logic: dict, verification: dict, perspective: dict) -> dict:
    def check(out):
        feedback = out["feedback"]
        ids = [f["feedback_id"] for f in feedback]
        if len(feedback) > 3 or len(set(ids)) != len(ids):
            raise ValueError("피드백은 최대 3개이며 ID는 고유해야 한다.")
        _require_paths(case["outline"], [f["path"] for f in feedback])

    payload = {"context": case, "parsed": parsed, "logic": logic, "verification": verification,
               "perspective": perspective}
    out = await llm.call("E", prompt("e_delivery"), payload, "EInput", "EOutput", check)
    # 점수는 모델이 아니라 서버가 B·C·D 결과에서 그대로 복사한다.
    out["scores"] = {
        "validity": logic["validity"],
        "reliability": verification["reliability"],
        "appropriateness": logic["appropriateness"],
        "fairness": perspective["fairness"],
    }
    return out


_KEYWORDS = [
    ("shocked", ("대박", "헉", "말도 안")),
    ("angry", ("우기", "억지", "무조건", "말이 안", "화나")),
    ("sad", ("모르겠", "포기", "어렵", "힘들", "아쉽")),
    ("proud", ("잘했", "좋은 근거", "훌륭", "좋아졌", "구체적")),
    ("happy", ("ㅋㅋ", "ㅎㅎ", "좋아", "고마", "재밌")),
    ("curious", ("?", "어떻게", "왜", "어디", "무엇", "어떤")),
]


def guess_expression(messages: list) -> str:
    """LLM 없이 거부기의 마지막 답변과 학생 말에서 표정을 추정한다. replay와 G 실패 시 사용한다."""
    text = " ".join(m["content"] for m in messages[-2:])
    return next((name for name, words in _KEYWORDS if any(w in text for w in words)), "neutral")


async def run_g(llm: LLMClient, messages: list) -> str:
    out = await llm.call("G", prompt("g_expression"), {"messages": messages}, "GInput", "GOutput")
    return out["expression"]


async def run_f(llm: LLMClient, payload: dict) -> str:
    request = payload["request"]
    name = "f_counterargument" if request["lesson"] == 3 else "f_" + request["mode"]
    out = await llm.call("F", prompt(name), payload, "FInput", "FOutput")
    return out["reply"]
