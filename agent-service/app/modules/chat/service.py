from uuid import UUID

from fastapi.sse import ServerSentEvent
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.graph.state import CompiledStateGraph

from app.core.logging import get_logger
from app.agents.schemas import AgentContext

logger = get_logger(__name__)


class ChatService:
    def __init__(self, agent: CompiledStateGraph):
        self.agent = agent

    async def chat_stream(
        self, thread_id: UUID, message: str, *, context: AgentContext | None = None,
    ):
        try:
            stream = await self.agent.astream_events(
                {"messages": [HumanMessage(content=message)]},
                {"configurable": {"thread_id": str(thread_id)}},
                version="v3",
                context=context,
            )

            async for event in stream:
                if event.get("method") != "messages":
                    continue

                data = event["params"]["data"][0]
                if isinstance(data, AIMessage):
                    if data.text:
                        yield ServerSentEvent(data=data.text, event="message")
                elif isinstance(data, dict):
                    delta = data.get("delta")
                    if isinstance(delta, dict) and delta.get("text"):
                        yield ServerSentEvent(data=delta["text"], event="message")

        except Exception:
            logger.exception("对话执行失败", thread_id=str(thread_id))
            yield ServerSentEvent(
                data={"message": "回复生成失败，请重试"},
                event="error",
            )
            return

        yield ServerSentEvent(data="END", event="done")
