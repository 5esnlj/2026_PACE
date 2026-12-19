"""예비 시연(replay): examples.json에 저장된 요청/응답 쌍만 재생한다. 네트워크 호출은 없다."""
from .. import contracts
from ..errors import ApiError

def _miss() -> ApiError:
    return ApiError(409, "REPLAY_MISS", "저장된 예시와 입력이 다릅니다.")


def _example(name: str) -> dict:
    return contracts.load_json("examples.json")[name]["payload"]


def _verdicts() -> dict:
    """내부 판정(타당/보완/재검토). 응답에는 넣지 않고 DB에만 저장한다."""
    return contracts.load_json("internal_verdicts.json")


def chat_names() -> list[str]:
    """ChatRequest로 시작하는 모든 예시 이름. 응답 예시는 같은 접미사의 ChatResponse다."""
    return [k for k in contracts.load_json("examples.json") if k.startswith("ChatRequest")]


def evaluate(request: dict) -> tuple[dict, dict]:
    """저장된 EvaluateRequest와 같을 때만 평가 결과(Result)와 피드백별 내부 판정을 반환한다."""
    if request != _example("EvaluateRequest"):
        raise _miss()
    return _example("EvaluateResponse")["result"], dict(_verdicts()["evaluation"])


def chat(request: dict) -> dict:
    """저장된 ChatRequest와 같을 때만 답변을 반환한다.

    예시의 evaluation_id(101)는 고정 ID가 아니므로 비교에서 제외한다.
    호출 전에 서버가 현재 평가와의 연결을 이미 검증했다.
    """
    strip = lambda r: {k: v for k, v in r.items() if k != "evaluation_id"}
    for name in chat_names():
        if strip(_example(name)) == strip(request):
            saved = _example("ChatResponse" + name[len("ChatRequest"):])
            return {"reply": saved["reply"], "expression": saved["expression"],
                    "verdict": _verdicts()["chat"].get(name)}
    raise _miss()
