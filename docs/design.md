# 升级设计与实现边界

目标：在已有服装知识库上完成“查订单 → 查商品 → 检索规则及洗护 → 综合回答”，并能沿代码学习 MySQL 和 HTTP API。此次按用户“直接改进并留下备份”的授权实现，保留原项目、原有未提交修改和虚拟环境。

## 数据与调用流程

```mermaid
flowchart TD
  UI[Streamlit 聊天] --> A[AgentService]
  HTTP[FastAPI /chat 与 /chat/stream] --> A
  A --> Q[Qwen Chat Completions]
  Q --> T[JSON Schema 校验与三个工具白名单]
  T --> O[get_order]
  T --> P[get_product]
  T --> K[search_knowledge]
  O --> DB[(SQLite / MySQL)]
  P --> DB
  K --> V[(原有 Chroma + 示例 TXT)]
  T --> R[结构化 tool 消息回传模型]
  R --> Q
  Q --> F[流式回答 + 实际查询来源]
  A --> H[隔离的本地 JSON 会话历史]
```

离线模式沿用工具接口，使用固定流程和本地 TXT 字面检索；不会调用 Qwen 或 Embedding。真实模式由模型选择工具，多轮执行，最多 8 轮、12 次工具调用，完整参数和结果可以在页面查看。这些记录用于调试，不是模型隐藏思维链。

## 实现选择

- 保留 Python、Streamlit、LangChain/Chroma 原 RAG；旧 `RagService().chain` 仍可用，检索加入近期历史上下文。
- Agent 使用 HTTPX 直接访问 Qwen 的 OpenAI 兼容 HTTP API，便于理解请求体、SSE 和 function calling；不依赖旧版 LangChain 的工具绑定能力。
- SQLAlchemy Core 定义两张表，SQLite 默认开箱运行；`DATABASE_URL` 切换到 MySQL+PyMySQL，业务工具不变。
- 金额使用整数分；一张模拟订单对应一种商品。多商品订单需要后续增加 `order_items` 表，本次不扩展。
- `get_order` 关联商品定制标记并执行 `evaluate_return`，返回可解释的三态判断。模型负责结合规则与洗护说明，日期和退货资格由代码计算。
- 查询日期按上海时区；从签收当天起以自然日差 0–7 为期限内。这是明确的模拟规则，不作为真实店铺或法律规则。
- 状态未知时追问，不写回用户声称的商品状态；没有实际退款、取消或退货写接口。
- 会话只持久化用户消息和成功完成的最终回答。工具记录由当前响应返回，不写入长期历史；中断回答不保存。
- 同一进程同一会话串行写，文件原子替换；本地 API 按单 worker 学习使用。多进程部署需要数据库会话存储和用户鉴权。
- 仅支持 TXT 导入；保留原有 PDF/Word 等可选依赖不代表已实现这些格式的解析。

## 验证与限制

离线任务集与单元测试可直接运行。真实 Agent 的分段工具参数、工具执行回传、SSE、失败与限额分支使用可控模拟模型测试。真实模型检查结果另见 `outputs/live-api-check.json`；MySQL 服务未在当前机器启动，不能将 SQL 方言编译测试当作 MySQL 连接实测。MySQL 的实际建表/查询核验脚本位于 `verify_mysql.py`，连接学习数据库后运行。
