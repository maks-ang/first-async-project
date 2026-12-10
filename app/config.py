from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")
    token_key: str
    token_minutes: int = 30
    redis_url: str = "redis://localhost:6380/0"
    rabbitmq_host: str = "localhost"


settings = Settings()
