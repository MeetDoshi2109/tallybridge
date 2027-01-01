"""
Application configuration loaded from environment variables.
"""
from pydantic_settings import BaseSettings
from pathlib import Path


class Settings(BaseSettings):
    engine_port: int = 8765
    engine_host: str = "127.0.0.1"
    debug: bool = False

    # Database
    database_url: str = "sqlite:///./tallybridge.db"

    # Security — disabled by default for local web mode; set AUTH_ENABLED=true to enforce Bearer tokens
    auth_enabled: bool = False
    session_token: str = ""

    # CORS origins (comma-separated for extra origins)
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000,http://localhost:4173,http://127.0.0.1:4173,http://localhost:8765,http://127.0.0.1:8765"

    # Tally defaults
    tally_host: str = "127.0.0.1"
    tally_port: int = 9000

    # File storage
    upload_dir: Path = Path("./uploads")
    temp_dir: Path = Path("./temp")

    # Cloud (optional)
    cloud_enabled: bool = False
    cloud_api_url: str = ""
    cloud_api_key: str = ""

    # Software updates — the GitHub repository the app checks against
    github_repo: str = "MeetDoshi2109/tallybridge"
    github_branch: str = "main"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
