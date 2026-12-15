from uuid import UUID

from datetime import datetime
from pydantic import Field, field_validator

from app.common.schemas import BaseSchema


class ChatThreadCreate(BaseSchema):
    """
    创建会话请求
    """
    title: str = Field(default="新会话", min_length=1, max_length=200)

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        title = value.strip()
        if not title:
            raise ValueError("标题不能为空")
        return title

class ChatThreadResponse(BaseSchema):
    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime

from typing import Any, Literal

class ChatMessageResponse(BaseSchema):
    role: Literal["user", "assistant"]
    content: str

class ChatHistoryResponse(BaseSchema):
    messages: list[ChatMessageResponse]
    thread_id: UUID