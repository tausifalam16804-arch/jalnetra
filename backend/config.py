"""Configuration management for JalNetra with safe .env and runtime DeepSeek settings."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT_DIR / ".env"
DB_PATH = ROOT_DIR / "data" / "jalnetra.db"
POWERBI_DIR = ROOT_DIR / "powerbi"
POWERBI_DATA_DIR = POWERBI_DIR / "data"
SQL_DIR = ROOT_DIR / "sql"
FRONTEND_DIR = ROOT_DIR / "frontend"

if ENV_FILE.exists():
    load_dotenv(ENV_FILE, override=True)


class RuntimeConfig:
    """Mutable runtime settings (supports live DeepSeek API key entry from Settings UI)."""

    def __init__(self) -> None:
        self.deepseek_api_key: str = os.getenv("DEEPSEEK_API_KEY", "").strip()
        self.deepseek_base_url: str = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").strip().rstrip("/")
        self.deepseek_model: str = os.getenv("DEEPSEEK_MODEL", "deepseek-chat").strip() or "deepseek-chat"
        self.app_port: int = int(os.getenv("APP_PORT", "8000"))

    @property
    def is_deepseek_live(self) -> bool:
        return bool(self.deepseek_api_key and len(self.deepseek_api_key) >= 12)

    def public_status(self) -> dict:
        key_preview = ""
        if self.is_deepseek_live:
            key_preview = f"{self.deepseek_api_key[:6]}...{self.deepseek_api_key[-4:]}"
        return {
            "mode": "deepseek-api" if self.is_deepseek_live else "local-nlp-engine",
            "is_deepseek_live": self.is_deepseek_live,
            "deepseek_base_url": self.deepseek_base_url,
            "deepseek_model": self.deepseek_model,
            "key_preview": key_preview,
        }

    def update_deepseek(self, api_key: str, model: str | None = None, base_url: str | None = None, persist: bool = False) -> dict:
        self.deepseek_api_key = api_key.strip()
        if model and model.strip():
            self.deepseek_model = model.strip()
        if base_url and base_url.strip():
            self.deepseek_base_url = base_url.strip().rstrip("/")
        if persist:
            lines = [
                f"DEEPSEEK_API_KEY={self.deepseek_api_key}",
                f"DEEPSEEK_BASE_URL={self.deepseek_base_url}",
                f"DEEPSEEK_MODEL={self.deepseek_model}",
                f"APP_PORT={self.app_port}",
            ]
            ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return self.public_status()


config = RuntimeConfig()
