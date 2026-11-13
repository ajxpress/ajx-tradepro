from typing import Generator
from uuid import UUID

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_token
from app.models.enums import Role
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if creds is None:
        raise UnauthorizedError("Missing bearer token")
    try:
        payload = decode_token(creds.credentials)
    except ValueError as exc:
        raise UnauthorizedError(str(exc))
    if payload.get("type") != "access":
        raise UnauthorizedError("Wrong token type")
    user_id_str = payload.get("sub")
    if not user_id_str:
        raise UnauthorizedError("Invalid token payload")

    user = db.get(User, UUID(user_id_str))
    if user is None or not user.is_active:
        raise UnauthorizedError("User not found or inactive")
    request.state.current_user = user
    return user


def require_roles(*roles: Role):
    def _inner(current_user: User = Depends(get_current_user)) -> User:
        if current_user.is_platform_admin:
            return current_user
        if current_user.role not in roles:
            raise ForbiddenError(f"Requires one of: {[r.value for r in roles]}")
        return current_user
    return _inner


def require_platform_admin(current_user: User = Depends(get_current_user)) -> User:
    if not current_user.is_platform_admin:
        raise ForbiddenError("Platform admin required")
    return current_user


def get_client_ip(request: Request) -> str | None:
    xff = request.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[0].strip()
    return request.client.host if request.client else None


def get_user_agent(request: Request) -> str | None:
    return request.headers.get("user-agent")