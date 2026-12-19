"""Vercel 배포용 진입점. API와 빌드된 프론트엔드(frontend/dist)를 한 함수에서 함께 서빙한다.

로컬 개발은 그대로 `uvicorn backend.main:app` + `npm run dev`를 쓴다.
"""
import os
from pathlib import Path

from fastapi.staticfiles import StaticFiles

# Vercel에서는 /tmp만 쓸 수 있다. 인스턴스마다 따로 생기고 재시작하면 시드로 돌아간다.
if os.environ.get("VERCEL"):
    os.environ.setdefault("DB_PATH", "/tmp/geobugi-demo.db")

from backend.main import create_app  # noqa: E402

app = create_app()
# lifespan이 첫 요청 전에 돌지 않는 환경을 대비해 미리 초기화한다(여러 번 불러도 안전).
app.state.ctx.db.init()

DIST = Path(__file__).resolve().parent / "frontend" / "dist"
if DIST.is_dir():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")
