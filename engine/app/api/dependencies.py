"""Shared FastAPI dependencies."""
from app.database.connection import get_db  # re-exported for convenience
from app.core.security import require_auth

__all__ = ["get_db", "require_auth"]
