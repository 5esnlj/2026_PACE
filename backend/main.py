"""FastAPI 앱 생성. 실행: uvicorn backend.main:app --host 127.0.0.1 --port 8000"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import Settings
from .context import AppContext
from .errors import ApiError
from .routes import demo, student, teacher


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"code": code, "message": message})


def create_app(settings: Settings = None, llm_transport=None, search_transport=None) -> FastAPI:
    settings = settings or Settings.from_env()
    ctx = AppContext(settings, llm_transport, search_transport)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        ctx.db.init()
        yield
        await ctx.close()

    app = FastAPI(title="거부기 백엔드", lifespan=lifespan)
    app.state.ctx = ctx
    app.add_middleware(
        CORSMiddleware, allow_origins=settings.frontend_origins, allow_methods=["GET", "POST"], allow_headers=["*"]
    )
    for module in (student, teacher, demo):
        app.include_router(module.router)

    @app.exception_handler(ApiError)
    async def api_error(_: Request, exc: ApiError):
        return _error(exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        return _error(422, "INVALID_INPUT", "요청 형식이 올바르지 않습니다.")

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, exc: StarletteHTTPException):
        if exc.status_code == 404:
            return _error(404, "NOT_FOUND", "없는 경로입니다.")
        return _error(422, "INVALID_INPUT", "지원하지 않는 요청입니다.")

    @app.exception_handler(Exception)
    async def unexpected(_: Request, exc: Exception):
        logging.getLogger("geobugi").exception("unexpected error")
        return _error(500, "MODEL_FAILED", "서버 내부 오류가 발생했습니다.")

    return app


app = create_app()
