"""直接阅读 HTTP + SSE 协议，理解 Chat Completions / function calling。"""
import json

import httpx

import config_data as config


class ModelError(RuntimeError):
    pass


class QwenClient:
    def stream(self, messages, tools):
        if not config.dashscope_api_key:
            raise ModelError("请在项目 .env 中设置 DASHSCOPE_API_KEY，或选择离线演示。")
        payload = {"model": config.chat_model_name, "messages": messages,
                   "tools": tools, "tool_choice": "auto", "stream": True,
                   "temperature": 0.1, "max_tokens": 1600, "enable_thinking": False}
        try:
            with httpx.Client(timeout=httpx.Timeout(90, connect=10)) as client:
                with client.stream("POST", config.qwen_base_url.rstrip("/") + "/chat/completions",
                                   headers={"Authorization": "Bearer " + config.dashscope_api_key}, json=payload) as response:
                    if response.status_code != 200:
                        raise ModelError(f"模型接口返回 HTTP {response.status_code}，请检查 Key、模型和 API 地址。")
                    finished = False
                    for line in response.iter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            finished = True
                            break
                        body = json.loads(data)
                        if body.get("error"):
                            raise ModelError("模型服务返回错误，请检查模型可用性或稍后重试。")
                        if body.get("choices"):
                            choice = body["choices"][0]
                            if choice.get("finish_reason") in {"length", "content_filter"}:
                                raise ModelError("模型输出被截断或拦截，请缩短问题后重试。")
                            yield choice.get("delta", {})
                    if not finished:
                        raise ModelError("模型流意外中断，本轮回答未保存，请重试。")
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            raise ModelError("模型网络请求或流数据异常，请检查连接后重试。") from None
