"""工具白名单与 JSON Schema；模型不能执行 SQL 或调用任意 Python。"""
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.exc import SQLAlchemyError


class OrderArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    order_id: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_-]{0,23}$", description="订单编号，例如 A1001")


class ProductArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    product_id: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_-]{0,23}$", description="商品编号，例如 P1001")


class SearchArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    query: str = Field(min_length=1, max_length=1500, description="带商品名称/材质的知识检索问题")


TOOL_MODELS = {"get_order": OrderArgs, "get_product": ProductArgs, "search_knowledge": SearchArgs}
DESCRIPTIONS = {
    "get_order": "查询模拟订单状态、购买及签收日期、商品编号和规则计算的退货判断。找不到时返回 found=false。",
    "get_product": "查询商品名称、材质、尺码、价格（分）、定制标记及洗护信息。",
    "search_knowledge": "检索售后规则和服装尺码、洗护、搭配知识。返回原文、source 和 chunk_id，用于引用。",
}
TOOL_SCHEMAS = [{"type": "function", "function": {
    "name": name, "description": DESCRIPTIONS[name], "parameters": model.model_json_schema()
}} for name, model in TOOL_MODELS.items()]


class ToolRegistry:
    def __init__(self, database, search):
        self.database = database
        self.search = search

    def execute(self, name, arguments, history=()):
        if name not in TOOL_MODELS:
            return {"error": "unknown_tool", "message": "只允许使用已注册的三个查询工具。"}
        try:
            args = TOOL_MODELS[name].model_validate(arguments).model_dump()
        except ValidationError:
            return {"error": "invalid_arguments", "message": "工具参数不符合 JSON Schema，请修正编号或查询。"}
        try:
            if name == "get_order":
                return self.database.get_order(**args)
            if name == "get_product":
                return self.database.get_product(**args)
            return self.search.search(**args, history=history)
        except SQLAlchemyError:
            return {"error": "database_unavailable", "message": "数据库不可用或尚未初始化，请运行 python manage.py init-db。"}
        except Exception:
            # 不把驱动 URL、API Key 或供应商原始异常交给模型/页面。
            return {"error": "tool_unavailable", "message": "工具暂时不可用，请检查服务配置后重试。"}
