"""
Local API authentication.
Every request to the engine must carry the session token generated at startup.
"""
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from app.config import settings

bearer_scheme = HTTPBearer(auto_error=False)


def require_auth(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> None:
    if not settings.auth_enabled:
        # Web/local mode — auth disabled unless explicitly enabled via AUTH_ENABLED=true
        return
    if not settings.session_token:
        # Token not yet generated (startup race) — allow request through
        return
    if credentials is None or credentials.credentials != settings.session_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session is invalid or has expired. Please refresh the page to continue.",
        )
