import os
from pathlib import Path
from pydantic_settings import BaseSettings

BASE_DIR = Path(__file__).resolve().parent.parent.parent  # c:\Users\shrav\workline
DEFAULT_KIT_DIR = BASE_DIR / "data" / "kit" / "ps2_mock_company"
DEFAULT_DB_PATH = BASE_DIR / "backend" / "workline.db"


class Settings(BaseSettings):
    app_name: str = "WORKLINE"
    app_tagline: str = "Every request has a route. Every action has an owner."
    environment: str = "development"
    database_url: str = os.getenv("DATABASE_URL", f"sqlite:///{DEFAULT_DB_PATH.as_posix()}")
    kit_dir: str = str(DEFAULT_KIT_DIR)
    # Reference date for the Meridian Components mock world ("early December 2026")
    world_date: str = "2026-12-02"
    # Mock tools HTTP endpoint (tools/mock_tools.py)
    mock_tools_url: str = os.getenv("MOCK_TOOLS_URL", "http://localhost:9000")
    mock_tools_log_path: str = os.getenv(
        "MOCK_TOOLS_LOG_PATH",
        "/tmp/tools_log.jsonl" if os.getenv("VERCEL") else str(BASE_DIR / "backend" / "tools_log.jsonl"),
    )
    mock_tools_mode: str = os.getenv(
        "MOCK_TOOLS_MODE",
        "local_log" if os.getenv("VERCEL") else "http_with_local_log",
    )
    # Optional configurable LLM provider (backend only; system works fully offline without it)
    llm_provider: str = os.getenv("LLM_PROVIDER", "none")  # none | openai | gemini | anthropic
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    llm_model: str = os.getenv("LLM_MODEL", "")
    cors_origins: str = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
