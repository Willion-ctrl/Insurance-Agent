import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from pwdlib import PasswordHash
from pwdlib.exceptions import HashVerificationError, UnknownHashError
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.infra.database import AsyncSessionFactory, engine
from .models import AuthSession, User
from .schemas import LoginRequest, RegisterRequest

COOKIE_NAME = "insurance_session"
password_hasher = PasswordHash.recommended()
dummy_hash = password_hasher.hash(secrets.token_urlsafe(32))


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def init_auth() -> None:
    """复用 users 表，仅创建缺失的认证表。"""
    async with engine.begin() as connection:
        await connection.run_sync(
            lambda sync: User.metadata.create_all(
                sync, tables=[User.__table__, AuthSession.__table__], checkfirst=True,
            )
        )


async def issue_session(session, user: User, previous_token: str | None) -> str:
    now = datetime.now(timezone.utc)
    await session.execute(delete(AuthSession).where(AuthSession.expires_at <= now))
    if previous_token:
        await session.execute(delete(AuthSession).where(
            AuthSession.token_hash == hash_token(previous_token),
        ))
    token = secrets.token_urlsafe(32)
    session.add(AuthSession(
        token_hash=hash_token(token), user_id=user.id,
        expires_at=now + timedelta(hours=settings.auth.session_hours),
    ))
    return token


async def register(body: RegisterRequest, previous_token: str | None):
    password_hash = await run_in_threadpool(password_hasher.hash, body.password)
    try:
        async with AsyncSessionFactory() as session, session.begin():
            existing = await session.scalar(select(User.id).where(or_(
                func.lower(User.username) == body.username,
                func.lower(User.email) == body.email,
            )))
            if existing is not None:
                raise HTTPException(409, "用户名或邮箱已被使用")
            user = User(
                username=body.username, email=body.email, password_hash=password_hash,
                display_name=body.display_name or body.username, status="active",
            )
            session.add(user)
            await session.flush()
            token = await issue_session(session, user, previous_token)
    except IntegrityError:
        raise HTTPException(409, "用户名或邮箱已被使用") from None
    return user, token


async def login(body: LoginRequest, previous_token: str | None):
    async with AsyncSessionFactory() as session:
        user = await session.scalar(select(User).where(or_(
            func.lower(User.username) == body.username.lower(),
            func.lower(User.email) == body.username.lower(),
        )))
    stored_hash = user.password_hash if user else dummy_hash
    try:
        valid = await run_in_threadpool(password_hasher.verify, body.password, stored_hash)
    except (HashVerificationError, UnknownHashError, ValueError):
        valid = False
    if not valid or user is None or user.status != "active":
        raise HTTPException(401, "用户名或密码错误")
    async with AsyncSessionFactory() as session, session.begin():
        token = await issue_session(session, user, previous_token)
    return user, token


async def logout(token: str | None) -> None:
    if token:
        async with AsyncSessionFactory() as session, session.begin():
            await session.execute(delete(AuthSession).where(
                AuthSession.token_hash == hash_token(token),
            ))
