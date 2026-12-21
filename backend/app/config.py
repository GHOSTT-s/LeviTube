"""Application configuration and workspace paths."""

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="LEVITUBE_",
        env_file=".env",
        extra="ignore",
    )

    app_name: str = "LeviTube Backend"
    app_version: str = "0.1.0"
    host: str = "127.0.0.1"
    port: int = 8765
    data_dir: Path = REPO_ROOT / "data"
    projects_dir: Path = REPO_ROOT / "projects"
    ollama_base_url: str = "http://127.0.0.1:11434"
    log_level: str = "INFO"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "levitube.db"

    def ensure_directories(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.projects_dir.mkdir(parents=True, exist_ok=True)


settings = Settings()
