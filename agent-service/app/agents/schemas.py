from dataclasses import dataclass
from typing import Literal, NotRequired

from langgraph.graph import MessagesState
from pydantic import BaseModel, Field

Intent = Literal[
    "chitchat",
    "recommendation_plan",
    "claim",
    "human_handoff",
    "fallback",
    "service_help",
    "purchase",
]

class RouteResult(BaseModel):
    """意图识别结果"""

    intent: Intent = Field(description="本轮消息应该进入的工作流")
    reason: str = Field(description="判断该意图的理由")

class InsuranceAgentState(MessagesState):
    """保险顾问主Graph的状态"""

    previous_workflow: NotRequired[Intent]
    active_workflow: NotRequired[Intent]
    routing_error: NotRequired[bool]


@dataclass(frozen=True)
class AgentContext:
    """请求侧提供的用户身份，通过运行时传递，模型不能修改。"""

    user_id: int
