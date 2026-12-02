"""连接专用学习数据库，实际验证 MySQL：建表/样例/固定查询/JOIN/绑定参数。"""
import json
from sqlalchemy import inspect, text

from database import ShopDatabase


def main():
    db = ShopDatabase()
    try:
        if db.engine.dialect.name != "mysql":
            raise SystemExit("当前 DATABASE_URL 不是 MySQL；请先按 docs/一周学习路线.md 配置。")
        db.init_demo()
        with db.engine.connect() as connection:
            version = connection.scalar(text("SELECT VERSION()"))
            # 注入字符串只作为值绑定，应匹配不到任何记录。
            count = connection.scalar(text("SELECT COUNT(*) FROM orders WHERE order_id = :oid"),
                                      {"oid": "A1001' OR 1=1 --"})
            assert count == 0
        assert {"orders", "products"}.issubset(inspect(db.engine).get_table_names())
        assert db.get_order("A1001")["found"]
        assert db.get_product("P1001")["found"]
        summary = db.sales_summary()
        assert summary
        assert all(type(row["sales_cents"]) is int for row in summary)
        json.dumps(summary, ensure_ascii=False)
        print(f"MySQL {version}：实际连接、建表、订单/商品查询、关联聚合、参数绑定及 JSON 输出全部通过。")
    finally:
        db.engine.dispose()


if __name__ == "__main__":
    main()
