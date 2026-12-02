"""SQLAlchemy Core：同一份表结构与固定参数化查询可用于 SQLite / MySQL。"""
import re
from datetime import timedelta
from pathlib import Path

from sqlalchemy import (Boolean, Column, Date, ForeignKey, Integer, MetaData,
                        String, Table, Text, create_engine, event, func, select)
from sqlalchemy.engine import make_url

import config_data as config
from business_rules import evaluate_return, today

metadata = MetaData()
products = Table(
    "products", metadata,
    Column("product_id", String(24), primary_key=True),
    Column("name", String(100), nullable=False),
    Column("material", String(100), nullable=False),
    Column("sizes", String(100), nullable=False),
    Column("price_cents", Integer, nullable=False),
    Column("customized", Boolean, nullable=False),
    Column("care", Text, nullable=False),
)
orders = Table(
    "orders", metadata,
    Column("order_id", String(24), primary_key=True),
    Column("product_id", ForeignKey("products.product_id"), nullable=False, index=True),
    Column("status", String(24), nullable=False),
    Column("purchased_at", Date, nullable=False),
    Column("delivered_at", Date),
    Column("quantity", Integer, nullable=False),
    Column("paid_cents", Integer, nullable=False),
    Column("item_condition", String(24), nullable=False),
    Column("tags_intact", Boolean),
)


def validate_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,23}", value):
        raise ValueError("编号须为字母开头、最多 24 位的字母/数字/下划线/连字符。")
    return value.upper()


def serialize(row):
    return {k: v.isoformat() if hasattr(v, "isoformat") else v for k, v in row.items()}


class ShopDatabase:
    def __init__(self, url=None):
        url = url or config.database_url
        parsed = make_url(url)
        if parsed.get_backend_name() == "sqlite":
            if parsed.database and parsed.database != ":memory:":
                Path(parsed.database).parent.mkdir(parents=True, exist_ok=True)
            self.engine = create_engine(url, connect_args={"check_same_thread": False})

            @event.listens_for(self.engine, "connect")
            def enable_foreign_keys(connection, _):
                connection.execute("PRAGMA foreign_keys=ON")
        elif parsed.get_backend_name() == "mysql":
            self.engine = create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 5})
        else:
            raise ValueError("仅支持 SQLite 和 MySQL。")

    def init_demo(self, as_of=None):
        """仅向空库写入样例；重复执行不会重置或覆盖已有订单。"""
        base = as_of or today()
        metadata.create_all(self.engine)
        with self.engine.begin() as conn:
            if conn.scalar(select(func.count()).select_from(products)) or conn.scalar(select(func.count()).select_from(orders)):
                return False
            conn.execute(products.insert(), [
                {"product_id": "P1001", "name": "羊毛针织衫", "material": "100% 羊毛", "sizes": "S,M,L,XL", "price_cents": 29900, "customized": False, "care": "优先遵循衣物洗标；允许水洗时用羊毛专用中性洗剂、30℃以下轻柔手洗，不揉搓不拧干，平铺阴干，禁止漂白和烘干。"},
                {"product_id": "P1002", "name": "纯棉基础 T 恤", "material": "100% 棉", "sizes": "S,M,L,XL,XXL", "price_cents": 9900, "customized": False, "care": "遵循洗标，30℃以下轻柔洗涤，深浅分洗，反面晾晒，勿漂白。"},
                {"product_id": "P1003", "name": "定制刺绣卫衣", "material": "80% 棉，20% 聚酯纤维", "sizes": "M,L,XL", "price_cents": 19900, "customized": True, "care": "遵循洗标，反面装洗衣袋、轻柔冷水洗涤；避开刺绣处揉搓和高温熨烫。"},
            ])
            rows = []
            for oid, pid, days, status, condition, tags, price in [
                ("A1001", "P1001", 12, "delivered", "new", True, 29900),
                ("A1002", "P1002", 3, "delivered", "new", True, 9900),
                ("A1003", "P1001", 0, "paid", "unknown", None, 29900),
                ("A1004", "P1003", 2, "delivered", "new", True, 19900),
                ("A1005", "P1002", 2, "delivered", "unknown", None, 9900),
                ("A1006", "P1002", 7, "delivered", "new", True, 9900),
            ]:
                rows.append({"order_id": oid, "product_id": pid, "status": status,
                             "purchased_at": base - timedelta(days=days + 2),
                             "delivered_at": base - timedelta(days=days) if status == "delivered" else None,
                             "quantity": 1, "paid_cents": price, "item_condition": condition, "tags_intact": tags})
            conn.execute(orders.insert(), rows)
        return True

    def get_product(self, product_id):
        product_id = validate_id(product_id)
        with self.engine.connect() as conn:
            row = conn.execute(select(products).where(products.c.product_id == product_id)).mappings().first()
        return {"found": bool(row), "product": serialize(row) if row else None}

    def get_order(self, order_id, as_of=None):
        order_id = validate_id(order_id)
        with self.engine.connect() as conn:
            row = conn.execute(select(orders).where(orders.c.order_id == order_id)).mappings().first()
            if row is None:
                return {"found": False, "order": None}
            product = conn.execute(select(products).where(products.c.product_id == row["product_id"])).mappings().one()
        return {"found": True, "order": serialize(row), "return_assessment": evaluate_return(row, product, as_of)}

    def sales_summary(self):
        """供 SQL 学习 / API 使用，未暴露给 Agent 任意 SQL 工具。"""
        query = (select(products.c.product_id, products.c.name,
                        func.count(orders.c.order_id).label("order_count"),
                        func.sum(orders.c.paid_cents).label("sales_cents"))
                 .select_from(products.join(orders)).group_by(products.c.product_id, products.c.name))
        with self.engine.connect() as conn:
            # MySQL SUM(整数分) 返回 Decimal；保持金额为整数分，避免转浮点损失精度。
            return [{**row, "sales_cents": int(row["sales_cents"])}
                    for row in conn.execute(query).mappings()]
