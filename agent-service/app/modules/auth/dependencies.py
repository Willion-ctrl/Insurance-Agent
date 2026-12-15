from fastapi import HTTPException, Request
from sqlalchemy import select
from sqlalchemy.sql import func

from app.infra.database import AsyncSessionFactory
from .models import AuthSession, User
from .service import COOKIE_NAME, hash_token


def require_browser_request(request: Request) -> None:
    """跨站页面无法通过简单表单发送此请求头。"""
    if request.headers.get("X-Requested-With") != "XMLHttpRequest":
        raise HTTPException(403, "缺少请求校验头")


async def get_current_user(request: Request) -> User:
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        require_browser_request(request)
    token = request.cookies.get(COOKIE_NAME)
    if not token or len(token) > 256:
        raise HTTPException(401, "请先登录")
    async with AsyncSessionFactory() as session:
        user = await session.scalar(
            select(User).join(AuthSession, AuthSession.user_id == User.id).where(
                AuthSession.token_hash == hash_token(token),
                AuthSession.expires_at > func.now(), User.status == "active",
            )
        )
    if user is None:
        raise HTTPException(401, "登录已失效，请重新登录")
    return user


async def get_current_user_id(request: Request) -> int:
    return (await get_current_user(request)).id
