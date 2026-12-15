from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

import httpx
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, select, text, update
from sqlalchemy.orm import Session

from app.core.exceptions import ApplicationError
from app.infra.database import get_session
from app.modules.auth.models import AuthSession, User
from app.modules.auth.router import router as auth_router
from app.modules.auth.service import COOKIE_NAME, hash_token
from app.modules.chat.router import router as chat_router
from app.modules.chat_threads.models import ChatThread
from app.modules.chat_threads.router import router as threads_router
from app.modules.orders.models import Order, PremiumQuote
from app.modules.orders.router import router as orders_router

HEADERS = {"X-Requested-With": "XMLHttpRequest"}


class TestSession:
    """使用真实 SQLite 执行查询，适配项目的异步 Session 接口。"""

    def __init__(self, engine):
        self.session = Session(engine, expire_on_commit=False)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        self.session.close()

    @asynccontextmanager
    async def begin(self):
        with self.session.begin():
            yield

    def add(self, value):
        self.session.add(value)

    async def scalar(self, query):
        return self.session.scalar(query)

    async def scalars(self, query):
        return self.session.scalars(query)

    async def execute(self, query):
        return self.session.execute(query)

    async def flush(self):
        self.session.flush()

    async def refresh(self, value):
        self.session.refresh(value)

    async def delete(self, value):
        self.session.delete(value)


class AuthTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = create_engine("sqlite://")
        with self.engine.begin() as connection:
            # SQLite 的自增主键使用 INTEGER，字段与现有 PostgreSQL users 表对应。
            connection.execute(text("""
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, username VARCHAR(80) NOT NULL UNIQUE,
                    email VARCHAR(160) NOT NULL UNIQUE, password_hash VARCHAR(255) NOT NULL,
                    display_name VARCHAR(100), status VARCHAR(30) NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL
                )
            """))
            AuthSession.__table__.create(connection)
            ChatThread.__table__.create(connection)
            connection.execute(text("""
                CREATE TABLE products (
                    id BIGINT PRIMARY KEY, name TEXT, clause_name TEXT, category TEXT,
                    insurer TEXT, image_url TEXT, description TEXT, min_premium NUMERIC,
                    max_premium NUMERIC, target_group TEXT, highlights TEXT, status TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """))
            connection.execute(text("""
                INSERT INTO products (id, name, clause_name, category, insurer, min_premium, status)
                VALUES (1, '演示医疗险', 'clause.pdf', 'medical', '演示公司', 100.00, 'active')
            """))
            PremiumQuote.__table__.create(connection)
            Order.__table__.create(connection)
        factory = lambda: TestSession(self.engine)
        self.patches = [
            patch("app.modules.auth.service.AsyncSessionFactory", factory),
            patch("app.modules.auth.dependencies.AsyncSessionFactory", factory),
            patch("app.modules.chat.router.AsyncSessionFactory", factory),
            patch("app.modules.orders.service.AsyncSessionFactory", factory),
        ]
        for item in self.patches:
            item.start()

        async def session_dependency():
            async with factory() as session:
                yield session

        self.app = FastAPI()
        self.app.include_router(auth_router)
        self.app.include_router(threads_router)
        self.app.include_router(chat_router)
        self.app.include_router(orders_router)
        self.app.state.agent = SimpleNamespace()
        self.app.state.thread_locks = {}
        self.app.dependency_overrides[get_session] = session_dependency

        @self.app.exception_handler(ApplicationError)
        async def handle(request, exc):
            return JSONResponse(status_code=exc.status_code, content={"message": exc.message})

        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app), base_url="http://test", headers=HEADERS,
        )

    async def asyncTearDown(self):
        await self.client.aclose()
        for item in reversed(self.patches):
            item.stop()
        self.engine.dispose()

    async def register(self, name="alice"):
        return await self.client.post("/api/v1/auth/register", json={
            "username": name, "email": f"{name}@example.com", "password": "test-password-123",
        })

    async def test_register_login_me_logout_and_revocation(self):
        response = await self.register()
        self.assertEqual(response.status_code, 201, response.text)
        user = response.json()["user"]
        self.assertEqual(user["displayName"], "alice")
        self.assertNotIn("password_hash", response.text)
        self.assertIn("HttpOnly", response.headers["set-cookie"])
        self.assertIn("SameSite=lax", response.headers["set-cookie"])
        token = self.client.cookies.get(COOKIE_NAME)
        with Session(self.engine) as session:
            stored_user = session.scalar(select(User))
            self.assertTrue(stored_user.password_hash.startswith("$argon2"))
            stored_session = session.scalar(select(AuthSession))
            self.assertEqual(stored_session.token_hash, hash_token(token))
            self.assertNotEqual(stored_session.token_hash, token)
        self.assertEqual((await self.client.get("/api/v1/auth/me")).json()["user"], user)
        response = await self.client.post("/api/v1/auth/login", json={
            "username": "ALICE@example.com", "password": "test-password-123",
        })
        self.assertEqual(response.status_code, 200, response.text)
        with Session(self.engine) as session:
            self.assertIsNone(session.get(AuthSession, hash_token(token)))
        login_token = self.client.cookies.get(COOKIE_NAME)
        self.assertEqual((await self.client.post("/api/v1/auth/logout")).status_code, 204)
        self.assertEqual((await self.client.get("/api/v1/auth/me")).status_code, 401)
        response = await self.client.get(
            "/api/v1/auth/me", headers={"Cookie": f"{COOKIE_NAME}={login_token}"},
        )
        self.assertEqual(response.status_code, 401)

    async def test_duplicate_invalid_and_wrong_credentials(self):
        self.assertEqual((await self.register()).status_code, 201)
        self.assertEqual((await self.register("ALICE")).status_code, 409)
        response = await self.client.post("/api/v1/auth/register", json={
            "username": "other", "email": "ALICE@example.com", "password": "test-password-123",
        })
        self.assertEqual(response.status_code, 409)
        for body in (
            {"username": "x", "email": "bad", "password": "short"},
            {"username": "valid", "email": "valid@example.com", "password": None},
        ):
            self.assertEqual((await self.client.post("/api/v1/auth/register", json=body)).status_code, 422)
        for username in ("alice", "missing"):
            response = await self.client.post("/api/v1/auth/login", json={
                "username": username, "password": "incorrect",
            })
            self.assertEqual(response.status_code, 401)

    async def test_expired_and_disabled_sessions(self):
        await self.register()
        with Session(self.engine) as session, session.begin():
            session.execute(update(AuthSession).values(
                expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
            ))
        self.assertEqual((await self.client.get("/api/v1/auth/me")).status_code, 401)
        await self.client.post("/api/v1/auth/login", json={
            "username": "alice", "password": "test-password-123",
        })
        with Session(self.engine) as session, session.begin():
            session.execute(update(User).values(status="disabled"))
        self.assertEqual((await self.client.get("/api/v1/auth/me")).status_code, 401)
        self.assertEqual((await self.client.post("/api/v1/auth/login", json={
            "username": "alice", "password": "test-password-123",
        })).status_code, 401)

    async def test_two_users_cannot_access_each_others_threads_or_forge_header(self):
        alice = (await self.register()).json()["user"]
        response = await self.client.post("/api/v1/chat-threads", json={"title": "alice private"})
        self.assertEqual(response.status_code, 200, response.text)
        thread_id = response.json()["id"]
        await self.register("bob")
        self.assertEqual((await self.client.get("/api/v1/chat-threads")).json(), [])
        headers = {**HEADERS, "x-user-id": str(alice["id"])}
        for method, path, body in (
            ("GET", f"/api/v1/chat-threads/{thread_id}/messages", None),
            ("PATCH", f"/api/v1/chat-threads/{thread_id}", {"title": "stolen"}),
            ("DELETE", f"/api/v1/chat-threads/{thread_id}", None),
            ("POST", "/api/v1/chat", {"thread_id": thread_id, "message": "查保单"}),
        ):
            response = await self.client.request(method, path, headers=headers, json=body)
            self.assertEqual(response.status_code, 400, response.text)
        self.client.cookies.clear()
        response = await self.client.get("/api/v1/chat-threads", headers={"x-user-id": str(alice["id"])})
        self.assertEqual(response.status_code, 401)

    async def test_mutations_require_csrf_header(self):
        await self.register()
        response = await self.client.post("/api/v1/auth/logout", headers={"X-Requested-With": ""})
        self.assertEqual(response.status_code, 403)

    async def test_demo_purchase_confirm_retry_and_cancel(self):
        await self.register()
        quote = await self.client.post("/api/v1/demo-orders/quotes", json={"product_id": 1})
        self.assertEqual(quote.status_code, 201, quote.text)
        quote_id = quote.json()["id"]
        self.assertEqual((await self.client.get("/api/v1/demo-orders")).json()["orders"], [])
        response = await self.client.post("/api/v1/demo-orders", json={
            "quote_id": quote_id, "total_premium": "0.01",
        })
        self.assertEqual(response.status_code, 201, response.text)
        order = response.json()
        self.assertEqual(order["total_premium"], "100.00")
        self.assertFalse(order["paid"])
        self.assertFalse(order["insured"])
        again = await self.client.post("/api/v1/demo-orders", json={"quote_id": quote_id})
        self.assertEqual(order["id"], again.json()["id"])
        self.assertEqual(len((await self.client.get("/api/v1/demo-orders")).json()["orders"]), 1)
        url = f"/api/v1/demo-orders/{order['id']}/cancel"
        self.assertEqual((await self.client.post(url)).json()["status"], "cancelled")
        self.assertEqual((await self.client.post(url)).json()["status"], "cancelled")
        replay = await self.client.post("/api/v1/demo-orders", json={"quote_id": quote_id})
        self.assertEqual(replay.json()["status"], "cancelled")

    async def test_demo_quote_expiration_and_product_status(self):
        from uuid import UUID
        await self.register()
        quote_id = (await self.client.post(
            "/api/v1/demo-orders/quotes", json={"product_id": 1},
        )).json()["id"]
        with Session(self.engine) as session, session.begin():
            session.execute(update(PremiumQuote).where(PremiumQuote.id == UUID(quote_id)).values(
                expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
            ))
        response = await self.client.post("/api/v1/demo-orders", json={"quote_id": quote_id})
        self.assertEqual(response.status_code, 409)
        quote_id = (await self.client.post(
            "/api/v1/demo-orders/quotes", json={"product_id": 1},
        )).json()["id"]
        with Session(self.engine) as session, session.begin():
            session.execute(text("UPDATE products SET status = 'inactive' WHERE id = 1"))
        response = await self.client.post("/api/v1/demo-orders", json={"quote_id": quote_id})
        self.assertEqual(response.status_code, 409)

    async def test_demo_orders_and_quotes_are_private(self):
        await self.register()
        quote_id = (await self.client.post(
            "/api/v1/demo-orders/quotes", json={"product_id": 1},
        )).json()["id"]
        order_id = (await self.client.post(
            "/api/v1/demo-orders", json={"quote_id": quote_id},
        )).json()["id"]
        await self.register("bob")
        for method, url, body in (
            ("GET", f"/api/v1/demo-orders/quotes/{quote_id}", None),
            ("POST", "/api/v1/demo-orders", {"quote_id": quote_id}),
            ("GET", f"/api/v1/demo-orders/{order_id}", None),
            ("POST", f"/api/v1/demo-orders/{order_id}/cancel", None),
        ):
            response = await self.client.request(method, url, json=body)
            self.assertEqual(response.status_code, 404, response.text)
        self.assertEqual((await self.client.get("/api/v1/demo-orders")).json()["orders"], [])

    async def test_agent_reads_saved_purchases_in_a_new_conversation(self):
        import json
        from uuid import uuid4
        from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
        from langgraph.checkpoint.memory import InMemorySaver
        from test_claim_workflow import ToolCallingModel
        from app.agents.orchestrator import init_insurance_agent
        from app.agents.schemas import AgentContext

        user = (await self.register()).json()["user"]
        quote_id = (await self.client.post(
            "/api/v1/demo-orders/quotes", json={"product_id": 1},
        )).json()["id"]
        order = (await self.client.post(
            "/api/v1/demo-orders", json={"quote_id": quote_id},
        )).json()
        model = ToolCallingModel(responses=[
            AIMessage(content="", tool_calls=[{
                "name": "query_my_demo_orders", "args": {}, "id": "remember-orders",
            }]),
            AIMessage(content="你的演示订购记录已查询"),
        ])
        with patch("app.agents.purchase_workflow.init_chat_model", return_value=model):
            graph = await init_insurance_agent(InMemorySaver())
            for _ in range(2):
                state = await graph.ainvoke(
                    {"messages": [HumanMessage("我买过哪些保险")]},
                    {"configurable": {"thread_id": str(uuid4())}},
                    context=AgentContext(user_id=user["id"]),
                )
                result = next(m for m in state["messages"] if isinstance(m, ToolMessage))
                records = json.loads(result.content)
                self.assertEqual(records["orders"][0]["id"], order["id"])
                self.assertEqual(records["orders"][0]["items"][0]["product_name"], "演示医疗险")
                self.assertFalse(records["orders"][0]["insured"])
