from fastapi import APIRouter, Request

from ..errors import invalid
from ..seed import STUDENT_TEAM_ID
from ..services import orchestrator, views
from .common import ctx_of, json_body, ok, query_request

router = APIRouter()


@router.get("/api/teams/{team_id}")
async def get_team(team_id: str, request: Request):
    ctx = ctx_of(request)
    req = query_request(request, "TeamViewRequest", team_id)
    if req["team_id"] != STUDENT_TEAM_ID:
        raise invalid("학생용 경로는 A모둠만 사용할 수 있습니다.")
    view = views.team_view(ctx.db, req["team_id"], req["lesson"], current_context_only=True)
    return ok("TeamViewResponse", {"run_mode": ctx.run_mode, **view})


@router.post("/api/evaluate")
async def evaluate(request: Request):
    body = await json_body(request, "EvaluateRequest")
    return ok("EvaluateResponse", await orchestrator.evaluate(ctx_of(request), body))


@router.post("/api/chat")
async def chat(request: Request):
    body = await json_body(request, "ChatRequest")
    return ok("ChatResponse", await orchestrator.chat(ctx_of(request), body))
