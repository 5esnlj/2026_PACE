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
# 내부 판정. 학생에게 보이지 않고 DB와 프롬프트 힌트에만 쓴다.
VERDICT_ORDER = {"재검토": 0, "보완": 1, "타당": 2}


def normalize_verdict(value):
    """'[타당]', ' 보완 ' 같은 표기를 정리한다. 알 수 없는 값은 None."""
    if not isinstance(value, str):
        return None
    v = value.strip(" []")
    return v if v in VERDICT_ORDER else None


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


async def run_e(llm: LLMClient, case: dict, parsed: dict, logic: dict, verification: dict, perspective: dict,
                verdicts: dict | None = None) -> dict:
    """verdicts를 넘기면 피드백별 내부 판정({feedback_id: 판정})을 채운다. 판정은 결과에서 제거된다."""
    found = {}

    def extract(out):
        found.clear()
        for f in out.get("feedback") or []:
            if isinstance(f, dict):
                v = normalize_verdict(f.pop("verdict", None))
                if v and "feedback_id" in f:
                    found[f["feedback_id"]] = v

    def check(out):
        feedback = out["feedback"]
        ids = [f["feedback_id"] for f in feedback]
        if len(feedback) > 3 or len(set(ids)) != len(ids):
            raise ValueError("피드백은 최대 3개이며 ID는 고유해야 한다.")
        _require_paths(case["outline"], [f["path"] for f in feedback])

    payload = {"context": case, "parsed": parsed, "logic": logic, "verification": verification,
               "perspective": perspective}
    out = await llm.call("E", prompt("e_delivery"), payload, "EInput", "EOutput", check, extract=extract)
    # 재검토가 필요한 피드백을 앞에 둔다(정렬은 안정적이라 같은 판정끼리는 모델 순서 유지).
    out["feedback"].sort(key=lambda f: VERDICT_ORDER.get(found.get(f["feedback_id"]), 3))
    if verdicts is not None:
        verdicts.update(found)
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


STUCK = r"모르겠|잘 모르|모름"
WRITE_FOR_ME = r"써 ?줘|써 ?주면|정리해 ?줘|정리해 ?주면|대신 써|고쳐 ?줘|고쳐 ?주면"
TELL_ANSWER = r"틀린 ?(데|곳|부분)|정답|답 ?알려|알려 ?줘"
JUST_OBEY = r"시키는 대로|하라는 대로|말하는 대로"


def _message_rule(agent: str, history: list, message: str) -> str:
    """학생 말 유형(막힘·대신 써 달라·답 알려 달라·시키는 대로)에 따른 이번 답변 지시. 해당 없으면 빈 문자열."""
    stuck = 1 + sum(bool(re.search(STUCK, m["content"])) for m in history if m["role"] == "user")
    if re.search(WRITE_FOR_ME, message):
        return ("학생이 글을 대신 써 달라고 했다. 한 문장으로 거절하고, 학생이 직접 쓸 다음 단계를 말한 뒤, "
                "다 쓰면 빠진 게 있는지 확인해 주겠다고 하고 끝내라.")
    if re.search(JUST_OBEY, message):
        return "학생이 네 말대로 고치겠다고 했다. 네 판단도 틀릴 수 있다고 말하고, 동의하는지와 그 이유를 물어라."
    if agent == "H" and re.search(TELL_ANSWER, message):
        return ("학생이 상대 글의 문제를 대신 찾아 달라고 했다. 대신 찾아 주지 말고 거절한 뒤, "
                "근거가 '문제가 있다'와 '이 해결책이 필요하다' 중 어디까지 뒷받침하는지 묻는 1단계 질문을 하라.")
    if re.search(STUCK, message):
        if stuck >= 3:
            return "학생이 여러 번 막혔다. 짧게 정리하고, 이 부분은 선생님께 같이 확인해 보라고 권하고 끝내라."
        if agent == "H" and stuck >= 2:
            return ("학생이 또 막혔다. 범위를 상대 글의 근거 하나로 좁혀, 그 자료가 누구에게서 나왔는지 묻는 "
                    "“A야, B야, 부기?” 양자택일 질문으로 끝내라.")
        return ("학생이 모르겠다고 했다. 지적을 되풀이하지 말고 범위를 좁혀, "
                "마지막 문장을 반드시 “A야, B야, 부기?” 같은 양자택일 질문으로 끝내라.")
    return ""


def verdict_hint(focus_verdict=None, recent=()) -> str:
    """내부 판정을 시스템 프롬프트에 덧붙인다. 학생에게는 라벨을 말하지 않는다."""
    lines = []
    if focus_verdict:
        lines.append(f"- 이 피드백 항목의 평가 판정: {focus_verdict}")
    if any(recent):
        lines.append("- 학생의 최근 답변 판정(오래된 순): " + ", ".join(v or "판정 없음" for v in recent))
    if not lines:
        return ""
    return ("\n\n## 내부 판정 (학생에게 라벨을 말하지 말 것)\n" + "\n".join(lines)
            + "\n대화 흐름을 정하는 참고용이다. '타당', '보완', '재검토'라는 말을 답변에 쓰지 마라.")


def _context_hint(history: list, message: str = "", agent: str = "F") -> str:
    """이전 거부기 답변을 시스템 프롬프트에 덧붙여 반복을 막고, 학생 말 유형에 맞는 이번 답변 지시를 더한다."""
    said = [m["content"] for m in history if m["role"] == "assistant"]
    hint = ""
    if said:
        lines = "\n".join(f"- {s}" for s in said[-3:])
        hint = ("\n\n## 이미 한 말 (반복 금지)\n아래는 네가 이 대화에서 이미 한 말이다. 같은 질문, 같은 시작 문구, "
                "같은 문장 구조를 다시 쓰지 말고 학생의 방금 답변에 맞춰 다음 단계로 넘어가라.\n" + lines)
    rule = _message_rule(agent, history, message) if agent != "J" else ""
    if rule:
        hint += "\n\n## 이번 답변 지시\n" + rule
    elif len(said) >= 2 and all(s.rstrip().endswith("?") for s in said[-2:]):
        hint += "\n\n최근 답변이 연달아 질문으로 끝났다. 이번 답변은 질문하지 말고 판단과 해야 할 일을 말하고 끝내라."
    return hint


def _too_similar(reply: str, history: list) -> bool:
    said = [m["content"] for m in history if m["role"] == "assistant"]
    return any(SequenceMatcher(None, reply, s).ratio() > 0.6 for s in said)


async def run_chat(llm: LLMClient, payload: dict, hint: str = "", notes: dict | None = None) -> str:
    """대화 모드에 맞는 에이전트(F·H·I·J)를 호출한다.

    hint는 서버가 덧붙이는 내부 지시(내부 판정)다. notes를 넘기면 학생 말에 대한 내부 판정을 notes['verdict']에 담는다.
    """
    request, history = payload["request"], payload["history"]
    agent, name, persona = CHAT_AGENTS[request["mode"]]
    system = ((prompt("geobugi_persona") + "\n\n" if persona else "") + prompt(name)
              + _context_hint(history, request["message"], agent) + (hint if persona else ""))

    similar, found = [], {}

    def extract(out):
        v = out.pop("verdict", None)
        found["verdict"] = normalize_verdict(v) if persona else None

    def check(out):
        if not persona:
            return
        msg = request["message"].strip(" \"'“”‘’.!?~")
        quoted = len(msg) >= 8 and msg in out["reply"]
        if quoted or _too_similar(out["reply"], history):
            similar.append(out["reply"])
            raise ValueError("학생 말 인용 또는 이전 답변과 거의 같음")

    try:
        out = await llm.call(agent, system, payload, "FInput", "FOutput", check, temperature=0.7, extract=extract)
    except ApiError:
        if not similar:
            raise
        # 반복만 문제였다면 거절된 답변을 보여 주고 한 번 더 시킨다. 그래도 같으면 대화를 끊지 않고 마지막 답변을 쓴다.
        retry = (system + "\n\n## 다시 쓰기\n방금 쓴 아래 답변은 이전 답변과 거의 같아서 버렸다. 같은 지적을 되풀이하지 말고, "
                 "학생이 방금 한 말 자체에 바로 반응해 대화를 한 단계 앞으로 옮겨라.\n- " + similar[-1])
        try:
            out = await llm.call(agent, retry, payload, "FInput", "FOutput", check, temperature=0.9, extract=extract)
        except ApiError:
            out = {"reply": similar[-1]}
    if notes is not None:
        notes["verdict"] = found.get("verdict")
    return finish_reply(request["mode"], strip_echo(out["reply"], request["message"]))
