"""환경변수 설정. .env 파일이 있으면 읽되 이미 설정된 환경변수는 덮어쓰지 않는다."""
import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BRAVE_WEB_SEARCH = "https://api.search.brave.com/res/v1/web/search"


def _load_dotenv(path: Path) -> None:
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _flag(value: str) -> bool:
    return value.strip().lower() in ("1", "true", "yes", "on")


@dataclass
class Settings:
    run_mode: str = "replay"
    db_path: Path = ROOT / "data" / "geobugi-demo.db"
    allow_demo_reset: bool = False
    frontend_origins: list = field(default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"])
    llm_base_url: str = ""
    llm_model: str = ""
    llm_api_key: str = ""
    search_api_url: str = ""
    search_api_key: str = ""
    llm_timeout: float = 25.0
    search_timeout: float = 6.0

    @classmethod
    def from_env(cls) -> "Settings":
        _load_dotenv(ROOT / ".env")
        env = os.environ.get
        run_mode = env("RUN_MODE", "replay").strip().lower()
        if run_mode not in ("live", "replay"):
            raise ValueError("RUN_MODE는 live 또는 replay여야 합니다.")
        db_path = Path(env("DB_PATH", "./data/geobugi-demo.db"))
        if not db_path.is_absolute():
            db_path = (ROOT / db_path).resolve()
        origins = [o.strip() for o in env("FRONTEND_ORIGINS", "").split(",") if o.strip()]
        return cls(
            run_mode=run_mode,
            db_path=db_path,
            allow_demo_reset=_flag(env("ALLOW_DEMO_RESET", "false")),
            frontend_origins=origins or cls().frontend_origins,
            llm_base_url=env("LLM_BASE_URL", "").strip(),
            llm_model=env("LLM_MODEL", "").strip(),
            llm_api_key=env("LLM_API_KEY", "").strip(),
            search_api_url=env("SEARCH_API_URL", "").strip() or BRAVE_WEB_SEARCH,
            search_api_key=env("SEARCH_API_KEY", "").strip(),
            llm_timeout=float(env("LLM_TIMEOUT_SECONDS", "25")),
            search_timeout=float(env("SEARCH_TIMEOUT_SECONDS", "6")),
        )
