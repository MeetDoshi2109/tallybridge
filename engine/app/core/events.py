"""
Application lifespan — startup and shutdown events.
"""
import secrets
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI

from app.config import settings
from app.database.connection import init_db

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # --- Startup ---
    logger.info("TallyBridge engine starting up…")

    # Ensure upload/temp directories exist
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    settings.temp_dir.mkdir(parents=True, exist_ok=True)

    # Initialise database
    await init_db()

    # Generate a session token for local API auth
    settings.session_token = secrets.token_urlsafe(32)
    logger.info("Session token generated.")
    logger.info("Application startup complete.")

    yield

    # --- Shutdown ---
    from app.integrations.tally.connection import aclose_clients
    await aclose_clients()
    logger.info("TallyBridge engine shutting down.")
