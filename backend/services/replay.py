"""예비 시연(replay): examples.json에 저장된 요청/응답 쌍만 재생한다. 네트워크 호출은 없다."""
from .. import contracts
from ..errors import ApiError

_CHAT_PAIRS = [
    ("ChatRequest", "ChatResponse"),
    ("ChatRequest_4", "ChatResponse_4"),
    ("ChatRequest_cross_examination", "ChatResponse_cross_examination"),
    ("ChatRequest_opponent_simulation", "ChatResponse_opponent_simulation"),
]


def _miss() -> ApiError:
    return ApiError(409, "REPLAY_MISS", "저장된 예시와 입력이 다릅니다.")


def _example(name: str) -> dict:
    return contracts.load_json("examples.json")[name]["payload"]


def evaluate(request: dict) -> dict:
    """저장된 EvaluateRequest와 같을 때만 평가 결과(Result)를 반환한다."""
    if request != _example("EvaluateRequest"):
        raise _miss()
    return _example("EvaluateResponse")["result"]


def chat(request: dict) -> dict:
    """저장된 ChatRequest와 같을 때만 답변을 반환한다.

    예시의 evaluation_id(101)는 고정 ID가 아니므로 비교에서 제외한다.
    호출 전에 서버가 현재 평가와의 연결을 이미 검증했다.
    """
    strip = lambda r: {k: v for k, v in r.items() if k != "evaluation_id"}
    for req_name, res_name in _CHAT_PAIRS:
        if strip(_example(req_name)) == strip(request):
            saved = _example(res_name)
            return {"reply": saved["reply"], "expression": saved["expression"]}
    raise _miss()
