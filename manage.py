"""学习用命令行：初始化数据库、导入示例知识、查看关联统计。"""
import argparse
import json

import config_data as config
from database import ShopDatabase


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["init-db", "ingest", "sales"])
    args = parser.parse_args()
    if args.command == "ingest":
        if not config.dashscope_api_key:
            parser.error("请先在 .env 设置 DASHSCOPE_API_KEY")
        from knowledge_base import KnowledgeBaseService
        service = KnowledgeBaseService()
        for file in sorted((config.BASE_DIR / "assets").glob("*.txt")):
            print(file.name, service.upload_by_str(file.read_text(encoding="utf-8-sig"), file.name))
    else:
        db = ShopDatabase()
        try:
            if args.command == "init-db":
                print("已创建 3 个商品、6 个模拟订单。" if db.init_demo() else "数据库已有数据，保留已有记录。")
            else:
                print(json.dumps(db.sales_summary(), ensure_ascii=False, indent=2))
        finally:
            db.engine.dispose()


if __name__ == "__main__":
    main()
