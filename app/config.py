from pathlib import Path
import os
from typing import Literal

from dotenv import dotenv_values
from pydantic import BaseModel, Field, SecretStr

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / "app"


class Settings(BaseModel):
    database_path: Path
    llm_provider: Literal["mock", "openai"] = "mock"
    openai_api_key: SecretStr | None = Field(default=None, exclude=True, repr=False)
    openai_model: str = Field(default="gpt-5.4-mini", min_length=1)
    llm_timeout: float = Field(default=20, ge=1, le=90)
    llm_max_output_tokens: int = Field(default=400, ge=128, le=1200)
    evaluator_provider: Literal["mock", "openai"] = "mock"
    evaluator_model: str = Field(default="gpt-5.4-mini", min_length=1)
    evaluator_timeout: float = Field(default=60, ge=1, le=180)
    evaluator_max_output_tokens: int = Field(default=8000, ge=512, le=24000)


def load_settings() -> Settings:
    local = dotenv_values(ROOT / ".env")
    value = os.getenv("DATABASE_PATH") or local.get("DATABASE_PATH") or "instance/greybridge.sqlite3"
    options = {}
    for name in ("llm_provider", "openai_api_key", "openai_model", "llm_timeout", "llm_max_output_tokens",
                 "evaluator_provider", "evaluator_model", "evaluator_timeout", "evaluator_max_output_tokens"):
        setting = os.getenv(name.upper(), local.get(name.upper()))
        if setting is not None:
            options[name] = setting
    return Settings(database_path=ROOT / value, **options)

