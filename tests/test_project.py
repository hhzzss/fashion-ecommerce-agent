import json
import unittest
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import httpx
from fastapi.testclient import TestClient
from langchain_core.messages import HumanMessage
from sqlalchemy import insert, select
from sqlalchemy.dialects import mysql
from sqlalchemy.exc import IntegrityError

import api
import config_data as config
from agent import AgentService
from agent_tools import ToolRegistry
from business_rules import evaluate_return, today
from database import ShopDatabase, orders
from file_history_store import get_history
from knowledge_search import KnowledgeSearch, contextual_query
from qwen_client import ModelError, QwenClient


class ProjectTest(unittest.TestCase):
    def setUp(self):
        work = config.BASE_DIR / "work"
        work.mkdir(exist_ok=True)
        self.temp = TemporaryDirectory(dir=work)
        self.root = Path(self.temp.name)
        self.db = ShopDatabase("sqlite:///" + (self.root / "test.db").as_posix())
        self.db.init_demo()
        self.agent = AgentService(mode="demo", database=self.db, history_dir=self.root / "history")

    def tearDown(self):
        self.db.engine.dispose()
        self.temp.cleanup()

    def test_seed_is_non_destructive(self):
        self.assertFalse(self.db.init_demo())
        self.assertEqual(sum(row["order_count"] for row in self.db.sales_summary()), 6)

    def test_database_join_and_money(self):
        result = self.db.get_order("a1001")
        self.assertEqual(result["order"]["product_id"], "P1001")
        self.assertEqual(result["order"]["paid_cents"], 29900)
        self.assertEqual(sum(row["sales_cents"] for row in self.db.sales_summary()), 109400)

    def test_sql_injection_is_rejected(self):
        with self.assertRaises(ValueError):
            self.db.get_order("A1001' OR 1=1 --")
        self.assertTrue(self.db.get_order("A1001")["found"])

    def test_mysql_decimal_sales_are_json_serializable_without_precision_loss(self):
        amount = 9007199254740993
        rows = [{"product_id": "P1001", "name": "商品", "order_count": 1,
                 "sales_cents": Decimal(amount)}]
        with patch.object(self.db.engine, "connect") as connect:
            connect.return_value.__enter__.return_value.execute.return_value.mappings.return_value = rows
            summary = self.db.sales_summary()
        self.assertIs(type(summary[0]["sales_cents"]), int)
        self.assertEqual(json.loads(json.dumps(summary))[0]["sales_cents"], amount)

    def test_mysql_query_uses_bind_parameters(self):
        statement = select(orders).where(orders.c.order_id == "A1001")
        compiled = statement.compile(dialect=mysql.dialect())
        self.assertNotIn("A1001", str(compiled))
        self.assertIn("A1001", compiled.params.values())

    def test_foreign_key_is_enforced(self):
        data = self.db.get_order("A1001")["order"]
        data.update(order_id="A9998", product_id="P9999", purchased_at=today(), delivered_at=today())
        with self.assertRaises(IntegrityError), self.db.engine.begin() as conn:
            conn.execute(insert(orders).values(**data))

    def test_return_boundaries(self):
        order = self.db.get_order("A1006")["order"]
        product = self.db.get_product("P1002")["product"]
        self.assertTrue(evaluate_return(order, product, today())["eligible"])
        self.assertFalse(evaluate_return(order, product, today() + timedelta(days=1))["eligible"])

    def test_unknown_and_future_dates(self):
        order = self.db.get_order("A1005")["order"]
        product = self.db.get_product("P1002")["product"]
        self.assertIsNone(evaluate_return(order, product)["eligible"])
        order["delivered_at"] = today() + timedelta(days=1)
        self.assertIsNone(evaluate_return(order, product)["eligible"])

    def test_washed_and_missing_tags_rejected(self):
        order = self.db.get_order("A1002")["order"]
        product = self.db.get_product("P1002")["product"]
        order["item_condition"] = "washed"
        self.assertFalse(evaluate_return(order, product)["eligible"])
        order["item_condition"] = "new"
        order["tags_intact"] = False
        self.assertFalse(evaluate_return(order, product)["eligible"])

    def test_tool_whitelist_and_schema(self):
        registry = ToolRegistry(self.db, KnowledgeSearch())
        for name, args in [("execute_sql", {"sql": "DROP TABLE orders"}),
                           ("get_order", {"order_id": "A1001", "sql": "SELECT 1"}),
                           ("get_order", {"order_id": 1001}), ("get_order", None),
                           ("search_knowledge", {"query": "x" * 1501})]:
            with self.subTest(name=name, args=args):
                self.assertIn("error", registry.execute(name, args))

    def test_tool_error_does_not_leak_exception(self):
        search = Mock()
        search.search.side_effect = RuntimeError("secret-token mysql://user:password@host")
        result = ToolRegistry(self.db, search).execute("search_knowledge", {"query": "羊毛"})
        self.assertEqual(result["error"], "tool_unavailable")
        self.assertNotIn("password", json.dumps(result))

    def test_history_isolated_and_path_safe(self):
        self.agent.run("A1001", "one")
        result = self.agent.run("那这件怎么洗？", "two")
        self.assertNotIn("get_order", [x["tool"] for x in result["trace"]])
        for name in ["../escape", "..\\escape", "E:\\escape", "a/b"]:
            with self.assertRaises(ValueError):
                get_history(name, self.root)

    def test_corrupt_history_is_preserved(self):
        history = get_history("bad", self.root)
        for corrupt in ["{broken", '{"wrong":"structure"}']:
            history.file_path.write_text(corrupt, encoding="utf-8")
            with self.assertRaises(ValueError):
                history.add_messages([HumanMessage(content="hi")])
            self.assertEqual(history.file_path.read_text(encoding="utf-8"), corrupt)

    def test_contextual_retrieval_and_entity_switch(self):
        self.assertIn("P1001", contextual_query("怎么洗", [{"content": "P1001 羊毛衫"}]))
        self.agent.run("查询订单 A1001", "switch")
        self.agent.run("查询订单 A1002", "switch")
        result = self.agent.run("那这件怎么洗？", "switch")
        self.assertEqual(result["trace"][0]["arguments"]["order_id"], "A1002")
        self.assertIn("P1002", result["trace"][-1]["arguments"]["query"])

    def test_full_demo_and_grounded_sources(self):
        result = self.agent.run("A1001 可以退吗，不能退怎么洗", "full")
        self.assertEqual([x["tool"] for x in result["trace"]], ["get_order", "get_product", "search_knowledge"])
        self.assertIn("平铺", result["answer"])
        self.assertTrue(any(s["source"] == "售后规则.txt" for s in result["sources"]))

    def test_not_found_stops_product_guessing(self):
        result = self.agent.run("订单 A9999", "missing")
        self.assertEqual([x["tool"] for x in result["trace"]], ["get_order"])
        self.assertEqual(result["sources"], [])

    def llm_agent(self, client):
        return AgentService(mode="llm", database=self.db, search=KnowledgeSearch(), client=client, history_dir=self.root / "history")

    def test_real_loop_reassembles_fragmented_tool_arguments(self):
        fake = Mock()
        fake.stream.side_effect = [
            iter([{"tool_calls": [{"index": 0, "id": "c1", "function": {"name": "get_order", "arguments": '{"order_'}}]},
                  {"tool_calls": [{"index": 0, "function": {"arguments": 'id":"A1001"}'}}]}]),
            iter([{"content": "已查询，"}, {"content": "超过无理由退货期限。"}]),
        ]
        result = self.llm_agent(fake).run("查订单 A1001", "llm")
        self.assertEqual(result["trace"][0]["arguments"], {"order_id": "A1001"})
        self.assertIn("超过", result["answer"])
        tool_messages = fake.stream.call_args_list[1].args[0]
        self.assertTrue(any(m["role"] == "tool" and m["tool_call_id"] == "c1" for m in tool_messages))

    def test_real_loop_blocks_unknown_tools_and_handles_invalid_json(self):
        fake = Mock()
        fake.stream.side_effect = [iter([{"tool_calls": [
            {"index": 0, "id": "c1", "function": {"name": "execute_sql", "arguments": '{"sql":"DROP TABLE orders"}'}},
            {"index": 1, "id": "c2", "function": {"name": "get_order", "arguments": '{bad json'}},
        ]}]), iter([{"content": "请提供有效订单号。"}])]
        result = self.llm_agent(fake).run("执行SQL", "unknown")
        self.assertEqual(result["trace"][0]["result"]["error"], "unknown_tool")
        self.assertEqual(result["trace"][1]["result"]["error"], "invalid_arguments")
        self.assertTrue(self.db.get_order("A1001")["found"])

    def test_tool_loop_limit_does_not_save_failed_turn(self):
        class RepeatingClient:
            def stream(self, messages, tools):
                yield {"tool_calls": [{"index": 0, "id": "again", "function": {"name": "get_order", "arguments": '{"order_id":"A1001"}'}}]}
        with self.assertRaises(ModelError):
            self.llm_agent(RepeatingClient()).run("A1001", "repeat")
        self.assertEqual(get_history("repeat", self.root / "history").messages, [])

    def test_failed_model_stream_does_not_save_partial_answer(self):
        class BrokenClient:
            def stream(self, messages, tools):
                yield {"content": "partial"}
                raise ModelError("network failure")
        with self.assertRaises(ModelError):
            self.llm_agent(BrokenClient()).run("hi", "broken")
        self.assertEqual(get_history("broken", self.root / "history").messages, [])

    def test_qwen_http_sse_protocol(self):
        def handler(request):
            data = json.loads(request.content)
            self.assertTrue(data["stream"])
            self.assertIn("tools", data)
            return httpx.Response(200, text='data: {"choices":[{"delta":{"content":"hello"}}]}\n\ndata: [DONE]\n\n')
        client = httpx.Client(transport=httpx.MockTransport(handler))
        with patch("qwen_client.httpx.Client", return_value=client), patch.object(config, "dashscope_api_key", "test-key"):
            self.assertEqual(list(QwenClient().stream([], [])), [{"content": "hello"}])

    def test_qwen_error_and_incomplete_sse(self):
        for response in [httpx.Response(401, text="secret"),
                         httpx.Response(200, text='data: {"choices":[{"delta":{"content":"partial"}}]}\n\n')]:
            client = httpx.Client(transport=httpx.MockTransport(lambda request: response))
            with patch("qwen_client.httpx.Client", return_value=client), patch.object(config, "dashscope_api_key", "test-key"):
                with self.assertRaises(ModelError):
                    list(QwenClient().stream([], []))

    def test_api_status_codes_and_validation(self):
        with patch("api.get_database", return_value=self.db), patch("api.get_agent", return_value=self.agent):
            client = TestClient(api.app)
            self.assertEqual(client.get("/health").status_code, 200)
            self.assertEqual(client.get("/orders/A1001").status_code, 200)
            self.assertEqual(client.get("/orders/A9999").status_code, 404)
            self.assertEqual(client.get("/products/P1001").status_code, 200)
            self.assertEqual(client.get("/orders/A1001%27").status_code, 422)
            self.assertEqual(client.post("/chat", json={"message": " "}).status_code, 422)
            self.assertEqual(client.post("/chat", json={"message": "hi", "session_id": "../bad"}).status_code, 422)
            response = client.post("/chat", json={"message": "A1001", "session_id": "http"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(len(response.json()["trace"]), 3)

    def test_api_stream_has_real_events(self):
        with patch("api.get_agent", return_value=self.agent):
            client = TestClient(api.app)
            response = client.post("/chat/stream", json={"message": "A1001", "session_id": "sse"})
            self.assertIn("event: tool_result", response.text)
            self.assertIn("event: token", response.text)
            self.assertIn("event: done", response.text)

    def test_api_model_errors_are_explicit(self):
        service = Mock()
        service.run.side_effect = ModelError("模型接口不可用")
        service.stream.side_effect = ModelError("模型接口不可用")
        with patch("api.get_agent", return_value=service):
            client = TestClient(api.app)
            self.assertEqual(client.post("/chat", json={"message": "hi"}).status_code, 502)
            self.assertIn("event: error", client.post("/chat/stream", json={"message": "hi"}).text)


if __name__ == "__main__":
    unittest.main()
