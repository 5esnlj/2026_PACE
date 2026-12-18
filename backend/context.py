"""단일 프로세스 앱 상태: 실행 모드, 초기화 세대 번호, 모둠별 순차 처리 잠금."""
import asyncio

from .config import Settings
from .database import Database
from .services.llm_client import LLMClient
from .services.search import SearchService


class AppContext:
    def __init__(self, settings: Settings, llm_transport=None, search_transport=None):
        self.settings = settings
        self.db = Database(settings.db_path)
        self.run_mode = settings.run_mode
        self.generation = 0
        self.llm = LLMClient(settings, llm_transport)
        self.search = SearchService(settings, search_transport)
        self._locks = {}

    def team_lock(self, team_id: int) -> asyncio.Lock:
        return self._locks.setdefault(team_id, asyncio.Lock())

    async def close(self) -> None:
        await self.llm.close()
        await self.search.close()
