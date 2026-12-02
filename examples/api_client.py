"""先启动 uvicorn api:app；演示普通 JSON 请求和流式 SSE 请求。"""
import json
from uuid import uuid4

import httpx


def main():
    session_id = uuid4().hex
    with httpx.Client(base_url="http://127.0.0.1:8000", timeout=120) as client:
        response = client.get("/orders/A1001")
        response.raise_for_status()
        print(json.dumps(response.json(), ensure_ascii=False, indent=2))
        response = client.post("/chat", json={"message": "A1001 能退吗？不能退怎么洗？", "session_id": session_id, "mode": "demo"})
        response.raise_for_status()
        print(response.json()["answer"])
        print("\n同一会话追问，使用 SSE：")
        with client.stream("POST", "/chat/stream", json={"message": "那这件怎么洗？", "session_id": session_id, "mode": "demo"}) as stream:
            stream.raise_for_status()
            for line in stream.iter_lines():
                if line.startswith("data:"):
                    event = json.loads(line[5:].strip())
                    if event["type"] == "token":
                        print(event["content"], end="", flush=True)
                    elif event["type"] == "error":
                        raise RuntimeError(event["message"])
        print()


if __name__ == "__main__":
    main()
