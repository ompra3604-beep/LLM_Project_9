"""Central configuration. Loads .env and validates it without printing secrets."""
import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

DEVELOPER_NAME = "Om Prakash"
DEVELOPER_TITLE = "Data Science & AI Engineer"

_PLACEHOLDERS = {"", "your_key", "your_groq_api_key_here", "your_newsapi_key_here"}


@dataclass(frozen=True)
class Settings:
    groq_api_key: str
    news_api_key: str
    groq_model: str
    temperature: float
    page_size: int
    timeout: int
    log_level: str
    log_queries: bool = True

    def missing(self) -> list[str]:
        """Names of required variables that are unset or still placeholders."""
        out = []
        if self.groq_api_key.strip() in _PLACEHOLDERS:
            out.append("GROQ_API_KEY")
        if self.news_api_key.strip() in _PLACEHOLDERS:
            out.append("NEWS_API_KEY")
        if not self.groq_model.strip():
            out.append("GROQ_MODEL")
        return out


def get_settings() -> Settings:
    return Settings(
        groq_api_key=os.getenv("GROQ_API_KEY", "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"),
        news_api_key=os.getenv("NEWS_API_KEY", "490a2890d6b24680bf2484a0704493c7"),
        groq_model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
        temperature=float(os.getenv("LLM_TEMPERATURE", "0.2")),
        page_size=int(os.getenv("NEWS_PAGE_SIZE", "10")),
        timeout=int(os.getenv("REQUEST_TIMEOUT_SECONDS", "30")),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        log_queries=os.getenv("LOG_QUERIES", "true").strip().lower() not in ("0", "false", "no"),
    )
