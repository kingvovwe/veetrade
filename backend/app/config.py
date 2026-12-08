from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "production"
    database_url: str
    jwt_secret: str
    jwt_expire_minutes: int = 720
    cors_origins: str = "http://localhost:5173"
    registration_code: str = ""
    max_accounts: int = 3  # 1 guest + 2 real accounts

    public_backend_url: str = ""
    kaggle_username: str = ""
    kaggle_key: str = ""
    kaggle_kernel_slug: str = "signal-trainer"

    market_base_urls: str = "https://data-api.binance.vision,https://api.binance.com"
    twelvedata_api_key: str = ""
    telegram_bot_token: str = ""

    scan_interval_seconds: int = 60
    enable_scheduler: bool = True

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def market_bases(self) -> list[str]:
        return [u.strip().rstrip("/") for u in self.market_base_urls.split(",") if u.strip()]

    @property
    def sqlalchemy_url(self) -> str:
        url = self.database_url
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://"):]
        if url.startswith("postgresql://"):
            url = "postgresql+psycopg2://" + url[len("postgresql://"):]
        return url


@lru_cache
def get_config() -> Settings:
    return Settings()  # type: ignore[call-arg]
