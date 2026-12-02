"""Responses SSE 适配为现有 Agent 使用的文本与工具调用事件。"""
from copy import deepcopy
import json

import httpx

import config_data as config
from qwen_client import ModelError


def response_input(messages):
    items = []
    for message in messages:
        if message["role"] == "system":
            continue
        if message["role"] == "tool":
            items.append({"type": "function_call_output", "call_id": message["tool_call_id"],
                          "output": message["content"]})
            continue
        if message.get("content"):
            items.append({"role": message["role"], "content": message["content"]})
        for call in message.get("tool_calls", []):
            items.append({"type": "function_call", "call_id": call["id"],
                          "name": call["function"]["name"], "arguments": call["function"]["arguments"]})
    return items


class ResponsesClient:
    def __init__(self):
        self._messages = []
        self._replay = []

    def stream(self, messages, tools):
        if not config.apikl_api_key:
            raise ModelError("请在项目 .env 中设置 APIKL_API_KEY。")
        # 同轮工具循环保留服务端 reasoning 项，避免丢失加密推理上下文。
        following = messages[len(self._messages):]
        continuation = (self._messages and messages[:len(self._messages)] == self._messages
                        and following and following[0].get("tool_calls")
                        and all(m["role"] == "tool" for m in following[1:]))
        if continuation:
            # 上次完整 output 已包含 assistant 文本与调用，不重复回放。
            inputs = self._replay + response_input(following[1:])
        else:
            inputs = response_input(messages)
        payload = {
            "model": config.apikl_model, "input": inputs,
            "instructions": "\n".join(m["content"] for m in messages if m["role"] == "system"),
            "tools": [{"type": "function", **tool["function"], "strict": False} for tool in tools],
            "tool_choice": "auto", "stream": True, "store": False,
            "reasoning": {"effort": config.apikl_reasoning_effort},
            "include": ["reasoning.encrypted_content"],
        }
        completed = False
        index = 0
        try:
            with httpx.Client(timeout=httpx.Timeout(180, connect=15)) as client:
                with client.stream("POST", config.apikl_base_url.rstrip("/") + "/responses",
                                   headers={"Authorization": "Bearer " + config.apikl_api_key}, json=payload) as response:
                    if response.status_code != 200:
                        raise ModelError(f"Responses 接口返回 HTTP {response.status_code}，请检查 APIKL Key、模型和地址。")
                    for line in response.iter_lines():
                        if not line.startswith("data:") or line[5:].strip() == "[DONE]":
                            continue
                        event = json.loads(line[5:].strip())
                        kind = event.get("type")
                        if kind == "response.output_text.delta":
                            yield {"content": event["delta"]}
                        elif kind == "response.output_item.done" and event["item"].get("type") == "function_call":
                            item = event["item"]
                            yield {"tool_calls": [{"index": index, "id": item["call_id"],
                                                   "function": {"name": item["name"], "arguments": item["arguments"]}}]}
                            index += 1
                        elif kind == "response.completed":
                            body = event["response"]
                            if body.get("status") != "completed":
                                raise ModelError("模型未完成回答，本轮未保存。")
                            self._messages = deepcopy(messages)
                            self._replay = inputs + body.get("output", [])
                            completed = True
                            break
                        elif kind in {"error", "response.failed", "response.incomplete", "response.refusal.delta"}:
                            raise ModelError("Responses 模型返回失败、拒答或不完整响应，本轮未保存。")
            if not completed:
                raise ModelError("Responses 流意外中断，本轮未保存，请重试。")
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            raise ModelError("Responses 网络请求或流数据异常，请检查连接后重试。") from None
