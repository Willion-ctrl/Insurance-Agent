# app/modules/chat/router.py
from typing import Annotated
import asyncio
from fastapi import APIRouter, Depends, Request
from fastapi.sse import EventSourceResponse

from app.infra.database import AsyncSessionFactory
from app.modules.chat_threads.exceptions import ChatThreadNotFound
from app.modules.chat_threads.repository import ChatThreadRepository

from .schema import ChatRequest
from .service import ChatService
from app.agents.schemas import AgentContext
from app.modules.auth.dependencies import get_current_user_id

router = APIRouter(prefix="/api/v1/chat", tags=["与AI对话接口"])


async def require_owned_thread(
    body: ChatRequest,
    user_id: Annotated[int, Depends(get_current_user_id)],
) -> AgentContext:
    async with AsyncSessionFactory() as session:
        thread = await ChatThreadRepository(session).required_owner(
            user_id, body.thread_id
        )
    if thread is None:
        raise ChatThreadNotFound()
    return AgentContext(user_id=user_id)


@router.post("", response_class=EventSourceResponse)
async def chat(
    body: ChatRequest,
    request: Request,
    context: AgentContext = Depends(require_owned_thread),
):
    thread_id = body.thread_id
    service = ChatService(request.app.state.agent)
    # 聊天路由中，在开始流式执行前取得该会话的锁
    lock = request.app.state.thread_locks.setdefault(str(thread_id), asyncio.Lock())

    async with lock:
        async for event in service.chat_stream(thread_id, body.message, context=context):
            yield event
