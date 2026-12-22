import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    telegram_bot_token: str
    telegram_user_id: int
    time_zone: str
    ai_provider: str
    anthropic_api_key: str
    anthropic_model: str
    google_api_key: str
    gemini_model: str
    monthly_ai_spend_limit_usd: float
    log_level: str
    rate_limit_per_minute: int
    google_client_secret: Path
    google_token_file: Path
    database_path: Path


def load_settings() -> Settings:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    user_id_text = os.getenv("TELEGRAM_USER_ID", "").strip()
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is missing. Copy .env.example to .env and add your bot token.")
    if not user_id_text:
        raise RuntimeError("TELEGRAM_USER_ID is missing. Add your numeric Telegram user ID.")

    try:
        user_id = int(user_id_text)
    except ValueError as exc:
        raise RuntimeError("TELEGRAM_USER_ID must contain digits only.") from exc

    return Settings(
        telegram_bot_token=token,
        telegram_user_id=user_id,
        time_zone=os.getenv("TIME_ZONE", "Asia/Kuala_Lumpur"),
        ai_provider=os.getenv("AI_PROVIDER", "anthropic").strip().lower(),
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", "").strip(),
        anthropic_model=os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-5"),
        google_api_key=os.getenv("GOOGLE_API_KEY", os.getenv("GEMINI_API_KEY", "")).strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip(),
        monthly_ai_spend_limit_usd=float(os.getenv("MONTHLY_AI_SPEND_LIMIT_USD", "5")),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        rate_limit_per_minute=int(os.getenv("RATE_LIMIT_PER_MINUTE", "20")),
        google_client_secret=ROOT_DIR / os.getenv(
            "GOOGLE_CLIENT_SECRET",
            "private/credentials.json",
        ),
        google_token_file=ROOT_DIR / os.getenv(
            "GOOGLE_TOKEN_FILE",
            "private/google-token.json",
        ),
        database_path=ROOT_DIR / "data/yana.db",
    )

