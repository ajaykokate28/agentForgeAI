import os
from dotenv import load_dotenv

load_dotenv()

class Settings:
    # Load environment variables from .env file
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-5.5")
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "sqlite:///./agentforge.db",
    )
    OPENAI_EMBEDDING_MODEL: str = os.getenv(
        "OPENAI_EMBEDDING_MODEL",
        "text-embedding-3-small",
    )
    AUTH_JWT_PUBLIC_KEY: str = os.getenv("AUTH_JWT_PUBLIC_KEY", "")
    AUTH_JWT_ISSUER: str = os.getenv("AUTH_JWT_ISSUER", "")
    AUTH_JWT_AUDIENCE: str = os.getenv("AUTH_JWT_AUDIENCE", "")
    REDIS_URL: str = os.getenv("REDIS_URL", "")
    RATE_LIMIT_REQUESTS: int = int(os.getenv("RATE_LIMIT_REQUESTS", "60"))
    RATE_LIMIT_WINDOW_SECONDS: int = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))
    OTLP_ENDPOINT: str = os.getenv("OTLP_ENDPOINT", "")
    OPENAI_INPUT_COST_USD_PER_M: float = float(
        os.getenv("OPENAI_INPUT_COST_USD_PER_M", "0")
    )
    OPENAI_OUTPUT_COST_USD_PER_M: float = float(
        os.getenv("OPENAI_OUTPUT_COST_USD_PER_M", "0")
    )

settings = Settings()