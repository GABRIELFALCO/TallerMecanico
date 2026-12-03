from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./taller.db"
    jwt_secret: str = "solo-para-desarrollo-cambie-esta-clave"
    jwt_algorithm: str = "HS256"
    session_hours: int = 8
    cookie_secure: bool = False
    frontend_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_otp_template: str = "login_otp"
    whatsapp_template_language: str = "es_MX"
    whatsapp_graph_api_version: str = "v27.0"

    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parent.parent / ".env", extra="ignore")

    @property
    def origins(self) -> list[str]:
        return [origin.strip() for origin in self.frontend_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
