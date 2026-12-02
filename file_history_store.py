"""兼容旧 LangChain JSON 历史；会话名校验 + 原子写入。"""
import json
import os
import re
from pathlib import Path
from threading import RLock
from uuid import uuid4

from langchain_core.chat_history import BaseChatMessageHistory
from langchain_core.messages import message_to_dict, messages_from_dict

import config_data as config

_locks = {}
_locks_guard = RLock()


def get_history(session_id, storage_path=None):
    return FileChatMessageHistory(session_id, storage_path or config.history_directory)


class FileChatMessageHistory(BaseChatMessageHistory):
    def __init__(self, session_id, storage_path):
        if not isinstance(session_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", session_id):
            raise ValueError("session_id 仅允许 1 至 64 位字母、数字、下划线和连字符。")
        self.file_path = Path(storage_path).resolve() / session_id
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        with _locks_guard:
            self.lock = _locks.setdefault(str(self.file_path), RLock())

    @property
    def messages(self):
        with self.lock:
            try:
                data = json.loads(self.file_path.read_text(encoding="utf-8"))
                return messages_from_dict(data)
            except FileNotFoundError:
                return []
            except (ValueError, KeyError, TypeError):
                # 不静默覆盖损坏的记录，让用户保留原文件再处理。
                raise ValueError("会话历史损坏，请新建会话；原文件已保留。") from None

    def _write(self, messages):
        temporary = self.file_path.with_name(self.file_path.name + "." + uuid4().hex + ".tmp")
        try:
            temporary.write_text(json.dumps([message_to_dict(m) for m in messages], ensure_ascii=False), encoding="utf-8")
            os.replace(temporary, self.file_path)
        finally:
            temporary.unlink(missing_ok=True)

    def add_messages(self, messages):
        with self.lock:
            self._write([*self.messages, *messages])

    def clear(self):
        with self.lock:
            self._write([])
