import json
import unittest
from unittest.mock import patch

import httpx

import config_data as config
from qwen_client import ModelError
from responses_client import ResponsesClient, response_input


def sse(*events):
    return "".join("data: " + json.dumps(event) + "\n\n" for event in events)


class ResponsesClientTest(unittest.TestCase):
    def test_tool_call_and_encrypted_reasoning_survive_next_request(self):
        reasoning = {"id": "rs_1", "type": "reasoning", "summary": [], "encrypted_content": "encrypted"}
        call = {"type": "function_call", "call_id": "call_1", "name": "get_order",
                "arguments": '{"order_id":"A1001"}'}
        requests = []

        def handler(request):
            payload = json.loads(request.content)
            requests.append(payload)
            self.assertFalse(payload["store"])
            self.assertNotIn("temperature", payload)
            if len(requests) == 1:
                self.assertEqual(payload["tools"][0]["name"], "get_order")
                return httpx.Response(200, text=sse(
                    {"type": "response.output_item.done", "item": call},
                    {"type": "response.completed", "response": {"status": "completed", "output": [reasoning, call]}}))
            self.assertEqual(payload["input"][-3:], [reasoning, call,
                {"type": "function_call_output", "call_id": "call_1", "output": '{"found":true}'}])
            return httpx.Response(200, text=sse(
                {"type": "response.output_text.delta", "delta": "已查询。"},
                {"type": "response.completed", "response": {"status": "completed", "output": []}}))

        transport = httpx.MockTransport(handler)
        http_client = httpx.Client
        with patch.object(config, "apikl_api_key", "test-key"), patch("responses_client.httpx.Client",
                side_effect=lambda **kwargs: http_client(transport=transport, **kwargs)):
            client = ResponsesClient()
            messages = [{"role": "system", "content": "查询订单"}, {"role": "user", "content": "A1001"}]
            tools = [{"type": "function", "function": {"name": "get_order", "parameters": {"type": "object"}}}]
            result = list(client.stream(messages, tools))
            self.assertEqual(result[0]["tool_calls"][0]["id"], "call_1")
            messages.extend([
                {"role": "assistant", "content": None, "tool_calls": [
                    {"id": "call_1", "function": {"name": "get_order", "arguments": call["arguments"]}}]},
                {"role": "tool", "tool_call_id": "call_1", "content": '{"found":true}'},
            ])
            self.assertEqual(list(client.stream(messages, tools)), [{"content": "已查询。"}])

    def test_error_and_truncated_stream_are_not_success(self):
        responses = [httpx.Response(401, text="private"),
                     httpx.Response(200, text=sse({"type": "response.output_text.delta", "delta": "partial"})),
                     httpx.Response(200, text=sse({"type": "response.incomplete"}))]
        for response in responses:
            with self.subTest(status=response.status_code), patch.object(config, "apikl_api_key", "test-key"), \
                    patch("responses_client.httpx.Client", return_value=httpx.Client(
                        transport=httpx.MockTransport(lambda request: response))):
                with self.assertRaises(ModelError) as caught:
                    list(ResponsesClient().stream([], []))
                self.assertNotIn("private", str(caught.exception))

    def test_message_conversion_preserves_function_call_ids(self):
        messages = [{"role": "assistant", "content": "先查询", "tool_calls": [
            {"id": "call_2", "function": {"name": "get_product", "arguments": "{}"}}]},
            {"role": "tool", "tool_call_id": "call_2", "content": "{}"}]
        inputs = response_input(messages)
        self.assertEqual(inputs[1]["call_id"], inputs[2]["call_id"])


if __name__ == "__main__":
    unittest.main()
