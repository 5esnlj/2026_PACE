from fastapi import APIRouter, Request

from ..errors import ApiError
from .common import ctx_of, json_body, ok

router = APIRouter()


@router.post("/api/demo/reset")
async def reset(request: Request):
    ctx = ctx_of(request)
    if not ctx.settings.allow_demo_reset:
        raise ApiError(403, "RESET_DISABLED", "데모 초기화가 비활성화되어 있습니다(ALLOW_DEMO_RESET=true 필요).")
    body = await json_body(request, "ResetRequest")
    ctx.db.reset()  # 실패하면 롤백되어 기존 DB와 모드가 유지된다.
    ctx.run_mode = body["run_mode"]
    ctx.generation += 1  # 진행 중이던 이전 요청의 결과는 저장하지 않는다.
    return ok("ResetResponse", {"reset": True, "run_mode": ctx.run_mode})
