"""라우트 공통: 입력 파싱과 계약 검증. 오류는 Error 형식(code, message)으로 변환된다."""
from fastapi import Request
from fastapi.responses import JSONResponse
from jsonschema import ValidationError

from .. import contracts
from ..context import AppContext
from ..errors import ApiError, invalid


def ctx_of(request: Request) -> AppContext:
    return request.app.state.ctx


def validated(name: str, payload) -> dict:
    try:
        contracts.check(name, payload)
    except ValidationError as e:
        raise invalid(contracts.describe(e))
    return payload


async def json_body(request: Request, name: str) -> dict:
    try:
        body = await request.json()
    except ValueError:
        raise invalid("본문이 올바른 JSON이 아닙니다.")
    return validated(name, body)


def parse_int(text: str, label: str) -> int:
    if not text.lstrip("-").isdigit():
        raise invalid(f"{label}는 정수여야 합니다.")
    return int(text)


def query_request(request: Request, name: str, team_id: str = None) -> dict:
    """경로의 team_id와 쿼리의 lesson으로 요청 객체를 만들어 계약으로 검증한다."""
    params = dict(request.query_params)
    payload = {}
    if team_id is not None:
        payload["team_id"] = parse_int(team_id, "team_id")
    if "lesson" in params:
        payload["lesson"] = parse_int(params.pop("lesson"), "lesson")
    payload.update(params)  # 허용되지 않은 쿼리는 계약 검증에서 거절된다.
    return validated(name, payload)


def ok(name: str, payload: dict) -> JSONResponse:
    """응답도 계약으로 검증한 뒤 반환한다."""
    try:
        contracts.check(name, payload)
    except ValidationError as e:
        raise ApiError(500, "MODEL_FAILED", "응답이 계약과 다릅니다: " + contracts.describe(e))
    return JSONResponse(payload)
