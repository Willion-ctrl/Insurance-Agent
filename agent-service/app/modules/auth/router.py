from fastapi import APIRouter, Depends, Request, Response

from app.core.config import settings
from . import service
from .dependencies import get_current_user, require_browser_request
from .models import User
from .schemas import LoginRequest, RegisterRequest, SessionResponse

router = APIRouter(prefix="/api/v1/auth", tags=["注册登录"])


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        service.COOKIE_NAME, token,
        max_age=settings.auth.session_hours * 3600, path="/api/v1",
        httponly=True, secure=settings.auth.cookie_secure, samesite="lax",
    )
    response.headers["Cache-Control"] = "no-store"


@router.post("/register", response_model=SessionResponse, status_code=201,
             dependencies=[Depends(require_browser_request)])
async def register(body: RegisterRequest, request: Request, response: Response):
    user, token = await service.register(body, request.cookies.get(service.COOKIE_NAME))
    set_session_cookie(response, token)
    return {"user": user}


@router.post("/login", response_model=SessionResponse,
             dependencies=[Depends(require_browser_request)])
async def login(body: LoginRequest, request: Request, response: Response):
    user, token = await service.login(body, request.cookies.get(service.COOKIE_NAME))
    set_session_cookie(response, token)
    return {"user": user}


@router.get("/me", response_model=SessionResponse)
async def me(response: Response, user: User = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    return {"user": user}


@router.post("/logout", status_code=204, dependencies=[Depends(require_browser_request)])
async def logout(request: Request):
    await service.logout(request.cookies.get(service.COOKIE_NAME))
    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    response.delete_cookie(service.COOKIE_NAME, path="/api/v1",
                           secure=settings.auth.cookie_secure, httponly=True, samesite="lax")
    return response
