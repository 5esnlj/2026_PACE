import httpx
import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from backend.services import search
from tests.helpers import MockLLM


@pytest.fixture
def make_client(tmp_path):
    """임시 SQLite DB로 앱을 만든다. 만든 클라이언트는 테스트가 끝나면 닫는다."""
    opened = []

    def make(mode="replay", reset=True, llm=None, search_transport=None, db_name="t.db", **extra):
        settings = Settings(
            run_mode=mode, db_path=tmp_path / db_name, allow_demo_reset=reset,
            llm_base_url="http://llm.test/v1", llm_model="m", llm_api_key="k",
            search_api_url="http://search.test/v1", search_api_key="sk", **extra,
        )
        app = create_app(settings, llm_transport=httpx.MockTransport(llm) if llm else None,
                         search_transport=search_transport)
        client = TestClient(app, raise_server_exceptions=False)
        client.__enter__()
        opened.append(client)
        return client

    yield make
    for c in opened:
        c.__exit__(None, None, None)


@pytest.fixture
def mock_llm():
    return MockLLM()


@pytest.fixture(autouse=True)
def public_dns(monkeypatch):
    """example 계열 호스트는 공개 IP, 127.0.0.1은 사설로 해석한다. 실제 DNS 조회는 하지 않는다."""
    monkeypatch.setattr(search, "resolve", lambda host: ["127.0.0.1"] if host in ("127.0.0.1", "localhost") else ["93.184.216.34"])
