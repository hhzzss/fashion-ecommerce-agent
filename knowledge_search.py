"""三个工具共用的检索。demo 为字面检索；llm 同时查询原有 Chroma。"""
import hashlib
import re

import config_data as config


def contextual_query(query, history):
    """把近期会话实体交给检索器，修复只用本轮代词检索的问题。"""
    recent = "\n".join(str(m.get("content", ""))[:1200] for m in history[-4:])
    return f"近期对话（仅用于确定商品/订单）：\n{recent}\n本轮检索：{query}" if recent else query


def terms(text):
    text = text.lower()
    words = set(re.findall(r"[a-z0-9_-]+", text))
    for word in re.findall(r"[\u4e00-\u9fff]+", text):
        words.update(word[i:i + 2] for i in range(len(word) - 1))
    return words


class KnowledgeSearch:
    def __init__(self, use_vectors=False):
        self.use_vectors = use_vectors
        self._store = None

    def search(self, query, history=()):
        query = contextual_query(query, history)
        chunks = []
        for path in sorted((config.BASE_DIR / "assets").glob("*.txt")):
            for index, part in enumerate(path.read_text(encoding="utf-8-sig").split("\n\n")):
                if part.strip():
                    chunks.append({"source": path.name, "chunk_id": f"local-{path.stem}-{index}", "content": part.strip()[:2200], "retrieval": "lexical"})
        query_terms = terms(query)
        scored = [(len(query_terms & terms(c["content"])), c) for c in chunks]
        results = [c for score, c in sorted(scored, key=lambda pair: pair[0], reverse=True) if score > 0][:4]
        if self.use_vectors:
            if self._store is None:
                from langchain_community.embeddings import DashScopeEmbeddings
                from vector_stores import VectorStoreService
                self._store = VectorStoreService(DashScopeEmbeddings(
                    model=config.embedding_model_name, dashscope_api_key=config.dashscope_api_key))
            docs = self._store.get_retriever().invoke(query)
            for doc in docs:
                results.append({"source": str(doc.metadata.get("source", "已上传知识")),
                                "chunk_id": str(doc.metadata.get("chunk_id") or hashlib.md5(doc.page_content.encode()).hexdigest()[:12]),
                                "content": doc.page_content[:2200], "retrieval": "chroma"})
        return {"query": query, "matches": results, "empty": not results}
