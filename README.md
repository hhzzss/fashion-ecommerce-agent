# 服装电商售后与导购 Agent

在原有 Streamlit + Chroma 服装 RAG 上加入 Qwen / APIKL Responses 工具调用、商品与订单数据、SQLite/MySQL、FastAPI 和任务评测。

> 帮我查一下订单 A1001，这件衣服能不能退？如果不能退，应该怎么清洗？

系统可以查询订单和商品、检索规则与洗护，再回答并展示工具记录与资料来源。没有订单号先追问，查无订单明确说明；只做查询与判断，不实际申请退款。

## 快速开始

建议使用 Python 3.12。在 PowerShell 中运行：

```powershell
git clone https://github.com/hhzzss/fashion-ecommerce-agent.git
Set-Location fashion-ecommerce-agent
python -m venv .venv
& '.\.venv\Scripts\Activate.ps1'
python -m pip install -r requirements.txt
python manage.py init-db
python -m streamlit run app_chat.py
```

打开 [Streamlit 聊天页面](http://localhost:8501)。默认使用 SQLite 和离线演示模式，无需 API Key。可以先查订单 A1001，再追问“那这件怎么洗？”。打开侧栏的“开发者调试”可查看工具调用。

## 两种模式

| 模式 | 规划与回答 | 检索 | 要求 |
| --- | --- | --- | --- |
| `demo` 离线演示 | 固定多步工作流，展示工具链 | assets TXT 字面检索 | 不需要 API Key |
| `llm` 真实 Agent | 所选模型自主选择工具，多轮执行，真实流式回答 | 原有 Chroma + assets 示例资料 | 对话模型 Key 与 DashScope Embedding Key |

### APIKL 模型接入

首次配置时将 `.env.example` 复制为 `.env`，再设置 `LLM_PROVIDER=apikl`、`APIKL_API_KEY`、`APIKL_BASE_URL=https://api.apikl.ai`、
`APIKL_MODEL=gpt-6.1-sol` 和 `APIKL_REASONING_EFFORT=high`。设 `AGENT_MODE=llm` 并重启聊天服务。
`responses_client.py` 使用 Responses SSE 接口，支持工具调用和结果回传；请求设置 `store=false`。
Embedding 继续读取独立的 `DASHSCOPE_API_KEY`，两家服务的 Key 不可互换。
没有可用的 Embedding Key 时可显式设 `USE_VECTOR_SEARCH=false` 使用本地文本检索，页面会标明当前检索方式。
项目 `.env` 已由 `.gitignore` 排除，不需要设置 Windows 用户级模型密钥。

使用 Qwen 对话时在 `.env` 中配置 `DASHSCOPE_API_KEY`，可配置 `QWEN_MODEL` 和 `QWEN_BASE_URL`；参考 `.env.example`。使用 APIKL 对话时按上节配置独立的模型 Key。密钥仅保存在项目 `.env`，不写入代码。2026-12-01 已验证 APIKL 对话与 DashScope Embedding 接口均可连接。

Key 可用后执行：

```powershell
python manage.py ingest
python -m streamlit run app_upload.py --server.port 8502
```

`ingest` 将四份示例 TXT（含新增售后规则）切分并写入 Chroma。上传页仅支持 TXT，包含 MD5 去重和来源/片段编号；PDF、Word 等解析流程尚未实现。聊天页面切换“真实 Agent”，或在 `.env` 设置 `AGENT_MODE=llm` 后重启。真实模式失败会明确报错，不会自动冒充离线结果。

## 三个工具

| 工具 | 参数 | 返回内容 |
| --- | --- | --- |
| `get_order` | `order_id` | 状态、购买/签收日期、商品编号、退货判断 |
| `get_product` | `product_id` | 材质、尺码、金额分、定制标记、洗护 |
| `search_knowledge` | `query` | 知识片段、source、chunk_id |

工具参数经过 JSON Schema 校验。只执行固定参数化查询，不提供任意 SQL。退货资格按签收日期由代码计算，`eligible` 有 true / false / null 三种状态；未知条件需追问。示例规则是模拟店铺七天无理由退货规则，质量售后单独处理。

样例：A1001 超期羊毛衫；A1002 期限内纯棉 T 恤；A1003 未签收；A1004 定制；A1005 商品状态未知；A1006 签收第七天。首次初始化按当天生成，重复初始化不覆盖旧订单，因此日后资格会随时间变化。

## HTTP API 与 MySQL 学习

```powershell
python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

打开 http://127.0.0.1:8000/docs ，包括 `GET /orders/{id}`、`GET /products/{id}`、`GET /reports/sales`、`POST /chat`、`POST /chat/stream`。流式接口返回 SSE 的工具、token、完成或错误事件。另一个终端运行 `python examples/api_client.py` 查看完整 API 调用与追问。

默认 `data/shop.db` 为 SQLite；配置 `DATABASE_URL=mysql+pymysql://...` 切换 MySQL。提供 `compose.yaml` 启动 MySQL 8.4 和 `verify_mysql.py` 进行真实连接核验，容器数据保存在项目的 `data/mysql`。也可以通过 `DATABASE_URL` 连接已有的 MySQL 实例。修改配置后重启 Streamlit 或 FastAPI。

完整教程：[一周学习路线](docs/一周学习路线.md)、[SQL 练习](docs/sql_practice.sql)、[设计与边界](docs/design.md)。这些是学习用本地 API，按单进程运行，尚无登录与订单归属校验。

## MySQL 与大模型联调演示

以下是 2026 年 12 月 2 日的实测截图。前两步在 MySQL 终端操作，后两步在 Streamlit 的“真实 Agent”模式中完成，演示使用 APIKL 接入的 `gpt-6.1-sol`。

### 1. 向 MySQL 写入新商品

在 `products` 表中插入 `P2001` 亚麻衬衫。记录包含 100% 亚麻材质、S 至 XL 尺码、15900 分（159.00 元）的价格、定制标记与洗护说明。MySQL 返回 `Query OK, 1 row affected`。

![MySQL 执行 INSERT，成功写入商品 P2001](docs/screenshots/mysql-insert-p2001.png)

### 2. 查询商品表，确认记录已入库

执行 `SELECT * FROM products;` 后返回 4 行，其中包含刚写入的 `P2001`。查询结果中的商品名称、价格和洗护说明与写入内容一致。

![MySQL 商品表查询结果包含新增商品 P2001](docs/screenshots/mysql-select-products.png)

### 3. 在 Agent 中查询 MySQL 新增商品

输入“查找P2001”后，Agent 返回亚麻衬衫的材质、价格、尺码和洗护提示，并标注数据来源 `[products / P2001]`。`P2001` 是此次手动加入 MySQL 的商品，通过聊天界面读到该记录，验证了 Agent 到 MySQL 的查询链路。回复也明确说明具体库存尚未查询。

![真实 Agent 从 MySQL 查到 P2001 并显示商品资料来源](docs/screenshots/agent-product-p2001.png)

### 4. 验证模型接入与查无订单时的行为

发出“我想要退货”后，Agent 先追问订单号。输入不存在的 `A001`，本次回复明确表示未查到该订单，并请用户核对编号，没有生成订单详情或给出退货结论。随后输入 `A1001`，Agent 查到关联商品 `P1001` 羊毛针织衫，依据签收距查询日 12 天，说明该订单已超过模拟店铺的七天无理由退货期限，并列出订单、商品与售后规则来源。

![真实 Agent 先追问订单号，查无 A001 后提示核对，再依据 A1001 给出售后判断](docs/screenshots/agent-order-validation.png)

## 测试与评测

按快速开始初始化 SQLite 演示数据库后运行：

```powershell
python -m unittest discover -s tests -v
python evaluate.py
# 有云端权限且已导入知识时，另行评测真实 Agent：
python evaluate.py --mode llm --output outputs/evaluation-llm.json
```

离线任务集覆盖缺号、查无记录、洗护追问、订单切换、定制、签收和七天边界。运行评测会生成 `outputs/evaluation-demo.json`，记录各场景的断言结果。测试套件还用模拟流校验模型工具循环。

## 关键文件

```text
agent.py / agent_tools.py     模型工具循环、固定演示、工具白名单
qwen_client.py               HTTP + SSE + Qwen function calling
database.py / business_rules.py  SQLite/MySQL 与业务规则
api.py / examples/api_client.py  FastAPI 与客户端
app_chat.py / app_upload.py   Streamlit 聊天、TXT 上传
knowledge_search.py          带近期上下文的工具检索
rag.py / vector_stores.py    保留的 LangChain RAG 链与 Chroma
knowledge_base.py            切分、持久化、MD5 去重、来源
file_history_store.py        隔离会话、原子保存、旧格式兼容
manage.py / verify_mysql.py  初始化、入库、统计、MySQL 核验
tests/ / eval_cases.json / evaluate.py  边界与任务评测
docs/                        一周教程、SQL、设计、演示截图
```

## 项目来源

本项目基于原有的 Streamlit + Chroma 服装知识库扩展，沿用 MIT 许可。[上游 KnowledgeBase-RAG-LLM-System](https://github.com/lhh737/KnowledgeBase-RAG-LLM-System) · [MIT 许可证](LICENSE)
