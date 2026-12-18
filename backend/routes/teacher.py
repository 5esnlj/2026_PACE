from fastapi import APIRouter, Request

from ..services import views
from .common import ctx_of, ok, query_request

router = APIRouter()


@router.get("/api/dashboard")
async def get_dashboard(request: Request):
    req = query_request(request, "DashboardRequest")
    return ok("DashboardResponse", views.dashboard(ctx_of(request).db, req["lesson"]))


@router.get("/api/dashboard/{team_id}")
async def get_detail(team_id: str, request: Request):
    req = query_request(request, "DetailRequest", team_id)
    view = views.team_view(ctx_of(request).db, req["team_id"], req["lesson"], current_context_only=False)
    return ok("DetailResponse", view)
