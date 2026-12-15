import unittest
import json
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import create_engine, insert, text
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError
from fastapi import FastAPI
import httpx

from app.agents.claim_tools import query_my_policies
from app.agents.orchestrator import init_insurance_agent, route_node
from app.agents.schemas import AgentContext, RouteResult
from app.agents.service_nodes import fallback_node
from app.modules.claims.models import Claim, Policy
from app.modules.claims.repository import ClaimRepository
from app.modules.chat.router import router as chat_router
from app.modules.auth.dependencies import get_current_user_id


class ToolCallingModel(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


class ClaimWorkflowTests(unittest.IsolatedAsyncioTestCase):
    async def test_context_reaches_tools_through_parent_graph(self):
        model = ToolCallingModel(responses=[
            AIMessage(content="", tool_calls=[{
                "name": "query_my_policies", "args": {}, "id": "policy-query",
            }]),
            AIMessage(content="已找到你的保单"),
        ])
        repository = MagicMock()
        repository.policies = AsyncMock(return_value=[])
        with (
            patch("app.agents.claim_workflow.init_chat_model", return_value=model),
            patch("app.agents.claim_tools.AsyncSessionFactory"),
            patch("app.agents.claim_tools.ClaimRepository", return_value=repository),
        ):
            graph = await init_insurance_agent(InMemorySaver())
            result = await graph.ainvoke(
                {"messages": [HumanMessage("查我的保单")]},
                {"configurable": {"thread_id": str(uuid4())}},
                context=AgentContext(user_id=7),
            )
        repository.policies.assert_awaited_once_with(7, None, 10)
        self.assertEqual(result["active_workflow"], "claim")
        self.assertEqual(result["messages"][-1].text, "已找到你的保单")
        self.assertTrue(any(isinstance(message, ToolMessage) for message in result["messages"]))
        self.assertNotIn("runtime", query_my_policies.args)
        self.assertNotIn("user_id", query_my_policies.args)

    async def test_sse_route_passes_owner_identity_and_streams_claim_reply(self):
        model = ToolCallingModel(responses=[
            AIMessage(content="", tool_calls=[{
                "name": "query_my_claims", "args": {}, "id": "claim-query",
            }]),
            AIMessage(content="案件正在审核中"),
        ])
        repository = MagicMock()
        repository.claims = AsyncMock(return_value=[])
        owner_repository = MagicMock()
        owner_repository.required_owner = AsyncMock(return_value=object())
        thread_id = uuid4()
        with (
            patch("app.agents.claim_workflow.init_chat_model", return_value=model),
            patch("app.agents.claim_tools.AsyncSessionFactory"),
            patch("app.agents.claim_tools.ClaimRepository", return_value=repository),
            patch("app.modules.chat.router.AsyncSessionFactory"),
            patch("app.modules.chat.router.ChatThreadRepository", return_value=owner_repository),
        ):
            graph = await init_insurance_agent(InMemorySaver())
            app = FastAPI()
            app.dependency_overrides[get_current_user_id] = lambda: 7
            app.state.agent = graph
            app.state.thread_locks = {}
            app.include_router(chat_router)
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test",
            ) as client:
                response = await client.post(
                    "/api/v1/chat", headers={"x-user-id": "7"},
                    json={"thread_id": str(thread_id), "message": "查理赔进度"},
                )
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/event-stream", response.headers["content-type"])
        data = [
            json.loads(line.removeprefix("data: "))
            for line in response.text.splitlines() if line.startswith("data: ")
        ]
        self.assertIn("案件正在审核中", data)
        self.assertIn("event: done", response.text)
        repository.claims.assert_awaited_once_with(7, None, None, 10)
        owner_repository.required_owner.assert_awaited_once_with(7, thread_id)

    async def test_static_nodes_and_routing_failure(self):
        graph = await init_insurance_agent(InMemorySaver())
        for query, intent, expected in (
            ("我要转人工", "human_handoff", "占位"),
            ("你能做什么", "service_help", "保单"),
        ):
            state = await graph.ainvoke(
                {"messages": [HumanMessage(query)]},
                {"configurable": {"thread_id": str(uuid4())}},
                context=AgentContext(user_id=7),
            )
            self.assertEqual(state["active_workflow"], intent)
            self.assertIn(expected, state["messages"][-1].text)
        with patch("app.agents.orchestrator.router.route", AsyncMock(side_effect=RuntimeError())):
            command = await route_node({"messages": [HumanMessage("补充一句")]})
        self.assertTrue(command.update["routing_error"])
        self.assertIn("暂时不可用", fallback_node(command.update)["messages"][0].text)
        with patch("app.agents.orchestrator.router.route", AsyncMock(
            return_value=RouteResult(intent="fallback", reason="信息不足"),
        )):
            command = await route_node({"messages": [HumanMessage("那个")]})
        self.assertFalse(command.update["routing_error"])
        self.assertIn("请补充", fallback_node(command.update)["messages"][0].text)

    async def test_missing_identity_fails_before_query(self):
        from app.agents.claim_tools import require_user
        with self.assertRaises(ValueError):
            require_user(SimpleNamespace(context=None))

    async def test_repository_filters_other_users(self):
        engine = create_engine("sqlite://")
        now = datetime.now(timezone.utc)
        try:
            # 与 PostgreSQL 共用查询表达式，在本地数据库验证归属过滤。
            with engine.begin() as connection:
                connection.execute(text("CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT, insurer TEXT)"))
                Policy.__table__.create(connection)
                Claim.__table__.create(connection)
                connection.execute(text("INSERT INTO products VALUES (1, '产品', '保险公司')"))
                for user_id in (7, 8):
                    policy_id = uuid4()
                    connection.execute(insert(Policy).values(
                        id=policy_id, user_id=user_id, product_id=1,
                        policy_number=f"P-{user_id}", status="active", effective_at=now,
                    ))
                    connection.execute(insert(Claim).values(
                        id=uuid4(), user_id=user_id, product_id=1, policy_id=policy_id,
                        claim_number=f"C-{user_id}", claim_type="medical", status="reviewing",
                        submitted_at=now, updated_at=now,
                    ))
            with Session(engine) as session:
                adapter = SimpleNamespace(execute=AsyncMock(side_effect=session.execute))
                repository = ClaimRepository(adapter)
                policies = await repository.policies(7, None, 10)
                self.assertEqual([row["policy_number"] for row in policies], ["P-7"])
                self.assertEqual(await repository.policies(7, "P-8", 10), [])
                claims = await repository.claims(7, None, None, 10)
                self.assertEqual([row["claim_number"] for row in claims], ["C-7"])
                self.assertEqual(await repository.claims(7, "C-8", None, 10), [])
                self.assertEqual(await repository.claims(7, None, "P-8", 10), [])
        finally:
            engine.dispose()

    async def test_query_failure_is_not_empty_records(self):
        from app.agents.claim_tools import encode_records
        model = ToolCallingModel(responses=[
            AIMessage(content="", tool_calls=[{
                "name": "query_my_policies", "args": {}, "id": "failed-query",
            }]),
            AIMessage(content="查询暂时不可用"),
        ])
        repository = MagicMock()
        repository.policies = AsyncMock(side_effect=SQLAlchemyError())
        with (
            patch("app.agents.claim_workflow.init_chat_model", return_value=model),
            patch("app.agents.claim_tools.AsyncSessionFactory"),
            patch("app.agents.claim_tools.ClaimRepository", return_value=repository),
        ):
            graph = await init_insurance_agent(InMemorySaver())
            result = await graph.ainvoke(
                {"messages": [HumanMessage("查保单")]},
                {"configurable": {"thread_id": str(uuid4())}},
                context=AgentContext(user_id=7),
            )
        tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
        self.assertIn("query_failed", tool_message.content)
        page = encode_records([{"status": "active"}, {"status": "active"}], 1, {"active": "有效"})
        self.assertTrue(page["has_more"])
        self.assertEqual(len(page["records"]), 1)


if __name__ == "__main__":
    unittest.main()
