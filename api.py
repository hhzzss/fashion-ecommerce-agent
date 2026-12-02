"""本地学习 API；Swagger: http://127.0.0.1:8000/docs。"""
import json
from functools import lru_cache
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import SQLAlchemyError

from agent import AgentService
from database import ShopDatabase, validate_id
from qwen_client import ModelError

app = FastAPI(title="服装电商售后与导购 Agent", version="1.0.0")


@lru_cache
def get_database():
    return ShopDatabase()


@lru_cache
def get_agent(mode=None):
    return AgentService(mode=mode, database=get_database())


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(min_length=1, max_length=4000, pattern=r"\S")
    session_id: str = Field(default_factory=lambda: uuid4().hex, pattern=r"^[A-Za-z0-9_-]{1,64}$")
    mode: str | None = Field(default=None, pattern=r"^(demo|llm)$")


@app.exception_handler(SQLAlchemyError)
async def database_error(request, exc):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=503, content={"detail": "数据库不可用或尚未初始化，请运行 python manage.py init-db。"})


@app.get("/health")
def health():
    return {"status": "ok", "service": "fashion-agent", "data": "simulated"}


def checked_id(value):
    try:
        return validate_id(value)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


@app.get("/orders/{order_id}")
def read_order(order_id: str):
    result = get_database().get_order(checked_id(order_id))
    if not result["found"]:
        raise HTTPException(404, "订单不存在，请核对订单号。")
    return result


@app.get("/products/{product_id}")
def read_product(product_id: str):
    result = get_database().get_product(checked_id(product_id))
    if not result["found"]:
        raise HTTPException(404, "商品不存在。")
    return result


@app.get("/reports/sales")
def sales():
    return {"currency": "CNY", "unit": "cents", "rows": get_database().sales_summary()}


@app.post("/chat")
def chat(request: ChatRequest):
    try:
        return get_agent(request.mode).run(request.message, request.session_id)
    except ModelError as exc:
        raise HTTPException(502, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


@app.post("/chat/stream")
def chat_stream(request: ChatRequest):
    def events():
        try:
            for event in get_agent(request.mode).stream(request.message, request.session_id):
                yield "event: " + event["type"] + "\ndata: " + json.dumps(event, ensure_ascii=False) + "\n\n"
        except (ModelError, ValueError) as exc:
            yield "event: error\ndata: " + json.dumps({"type": "error", "message": str(exc)}, ensure_ascii=False) + "\n\n"
    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
