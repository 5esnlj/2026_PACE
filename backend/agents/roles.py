"""A–J 에이전트. 각 함수는 프롬프트 파일 + 입력 계약 + 출력 계약으로 공통 LLM 호출을 감싼다."""
import re
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

from .. import contracts
from ..errors import ApiError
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


def strip_echo(reply: str, message: str) -> str:
    """답변이 학생 메시지를 그대로 따라 쓰며 시작하면 그 부분(뒤따르는 '라고' 같은 인용 조사 포함)을 떼어 낸다."""
    msg = message.strip()
    if not msg or not reply.startswith(msg):
        return reply
    rest = reply[len(msg):].lstrip(" \"'“”‘’,.!?~")
    if re.match(r"(이?라고|이?라는|이?란)\b", rest):
        parts = re.split(r"(?<=[.?!])\s+", rest, maxsplit=1)
        rest = parts[1] if len(parts) > 1 else ""
    return rest or reply


# 대화 모드별 에이전트: (에이전트, 프롬프트, 거부기 말투 적용 여부). 입출력 계약은 FInput/FOutput을 함께 쓴다.
CHAT_AGENTS = {
    "counterargument": ("F", "f_counterargument", True),
    "critical_reading": ("H", "h_critical_reading", True),
    "cross_examination": ("I", "i_cross_examination", True),
    "opponent_simulation": ("J", "j_opponent_simulation", False),
}


def add_bugi(reply: str) -> str:
    """거부기 답변의 마지막 문장만 ', 부기'로 끝낸다. 중간 문장에 붙은 '부기'는 뗀다."""
    text = re.sub(r",?\s*(?<!거)부기(?=[.?!~]+\s+\S)", "", reply.rstrip())
    body = text.rstrip(".?!~ ")
    if re.search(r"(?<!거)부기$", body):
        return text
    mark = text[len(body):].strip()[:1] or "."
    return f"{body}, 부기{mark}"


def finish_reply(mode: str, reply: str) -> str:
    return add_bugi(reply) if CHAT_AGENTS[mode][2] else reply


def _context_hint(history: list, message: str = "") -> str:
    """이전 거부기 답변을 시스템 프롬프트에 덧붙여 반복을 막고, 질문이 이어지면 이번엔 판단으로 끝내게 한다."""
    said = [m["content"] for m in history if m["role"] == "assistant"]
    hint = ""
    if said:
        lines = "\n".join(f"- {s}" for s in said[-3:])
        hint = ("\n\n## 이미 한 말 (반복 금지)\n아래는 네가 이 대화에서 이미 한 말이다. 같은 질문, 같은 시작 문구, "
                "같은 문장 구조를 다시 쓰지 말고 학생의 방금 답변에 맞춰 다음 단계로 넘어가라.\n" + lines)
    if re.search(r"모르겠|잘 모르|모름", message):
        hint += ("\n\n## 이번 답변 지시\n학생이 모르겠다고 했다. 지적을 되풀이하지 말고 범위를 좁혀, "
                 "마지막 문장을 반드시 “A야, B야, 부기?” 같은 양자택일 질문으로 끝내라.")
    elif len(said) >= 2 and all(s.rstrip().endswith("?") for s in said[-2:]):
        hint += "\n\n최근 답변이 연달아 질문으로 끝났다. 이번 답변은 질문하지 말고 판단과 해야 할 일을 말하고 끝내라."
    return hint

def _too_similar(reply: str, history: list) -> bool:
    said = [m["content"] for m in history if m["role"] == "assistant"]
    return any(SequenceMatcher(None, reply, s).ratio() > 0.6 for s in said)


async def run_chat(llm: LLMClient, payload: dict) -> str:
    """대화 모드에 맞는 에이전트(F·H·I·J)를 호출한다."""
    request, history = payload["request"], payload["history"]
    agent, name, persona = CHAT_AGENTS[request["mode"]]
    system = (prompt("geobugi_persona") + "\n\n" if persona else "") + prompt(name) + _context_hint(history, request["message"])

    similar = []

    def check(out):
        if not persona:
            return
        msg = request["message"].strip(" \"'“”‘’.!?~")
        quoted = len(msg) >= 8 and msg in out["reply"]
        if quoted or _too_similar(out["reply"], history):
            similar.append(out["reply"])
            raise ValueError("학생 말 인용 또는 이전 답변과 거의 같음")

    try:
        out = await llm.call(agent, system, payload, "FInput", "FOutput", check, temperature=0.7)
    except ApiError:
        if not similar:
            raise
        # 반복만 문제였다면 대화를 끊지 않고 마지막 답변을 쓴다.
        out = {"reply": similar[-1]}
    return finish_reply(request["mode"], strip_echo(out["reply"], request["message"]))