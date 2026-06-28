from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    host: str = "127.0.0.1"
    port: int = 8000
    database_url: str = ""
    model_api_key: str = ""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    def public_snapshot(self) -> dict:
        """返回不包含敏感信息的配置快照。"""
        return {
            "host": self.host,
            "port": self.port,
        }
