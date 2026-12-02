"""TXT 切分、带来源的 Chroma 持久化与 MD5 去重。"""
import hashlib
from datetime import datetime
from pathlib import Path

from langchain_chroma import Chroma
from langchain_community.embeddings import DashScopeEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

import config_data as config


def get_string_md5(input_str, encoding="utf-8"):
    return hashlib.md5(input_str.encode(encoding)).hexdigest()


def check_md5(md5_str):
    path = Path(config.md5_path)
    return path.exists() and md5_str in path.read_text(encoding="utf-8").splitlines()


def save_md5(md5_str):
    with Path(config.md5_path).open("a", encoding="utf-8") as file:
        file.write(md5_str + "\n")


class KnowledgeBaseService:
    def __init__(self):
        if not config.dashscope_api_key:
            raise ValueError("请先设置 DASHSCOPE_API_KEY。")
        self.chroma = Chroma(collection_name=config.collection_name,
                             embedding_function=DashScopeEmbeddings(model=config.embedding_model_name, dashscope_api_key=config.dashscope_api_key),
                             persist_directory=config.persist_directory)
        self.spliter = RecursiveCharacterTextSplitter(chunk_size=config.chunk_size, chunk_overlap=config.chunk_overlap,
                                                     separators=config.separators, length_function=len)

    def upload_by_str(self, data, filename):
        if not isinstance(data, str) or not data.strip():
            raise ValueError("不能导入空文档。")
        digest = get_string_md5(data)
        if check_md5(digest):
            return "[Repeat] 内容已存在知识库"
        chunks = self.spliter.split_text(data)
        ids = [f"{digest}-{index}" for index in range(len(chunks))]
        metadatas = [{"source": Path(filename).name, "chunk_id": chunk_id,
                      "create_time": datetime.now().isoformat(timespec="seconds"), "operator": "客户"}
                     for chunk_id in ids]
        # 固定 ID 使中断后重试幂等；只有向量全部写入成功才记录 MD5。
        self.chroma.add_texts(chunks, metadatas=metadatas, ids=ids)
        save_md5(digest)
        return f"[Success] 已载入 {len(chunks)} 个片段"
