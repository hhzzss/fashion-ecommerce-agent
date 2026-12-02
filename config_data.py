"""配置只从项目 .env / 环境变量读取；路径始终相对项目根目录。"""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")
dashscope_api_key = os.getenv("DASHSCOPE_API_KEY", "")
chat_model_name = os.getenv("QWEN_MODEL", "qwen-plus")
embedding_model_name = os.getenv("EMBEDDING_MODEL", "text-embedding-v4")
qwen_base_url = os.getenv("QWEN_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
llm_provider = os.getenv("LLM_PROVIDER", "qwen").lower()
apikl_api_key = os.getenv("APIKL_API_KEY", "")
apikl_base_url = os.getenv("APIKL_BASE_URL", "https://api.apikl.ai")
apikl_model = os.getenv("APIKL_MODEL", "gpt-6.1-sol")
apikl_reasoning_effort = os.getenv("APIKL_REASONING_EFFORT", "high")
use_vector_search = os.getenv("USE_VECTOR_SEARCH", "true").lower() == "true"
database_url = os.getenv("DATABASE_URL", "sqlite:///" + (BASE_DIR / "data" / "shop.db").as_posix())
agent_mode = os.getenv("AGENT_MODE", "demo")
history_directory = str(BASE_DIR / "chat_history")
md5_path = str(BASE_DIR / "md5.text")
collection_name = "rag"
persist_directory = str(BASE_DIR / "chroma_db")
chunk_size = 700
chunk_overlap = 100
separators = ["\n\n", "\n", "。", "！", "？", " ", ""]
max_spliter_char_number = chunk_size
# 旧变量名为兼容保留，含义是 top-k，不是相似度分数阈值。
similarity_threshold = 4
session_config = {"configurable": {"session_id": "user_001"}}
