"""
Bruce 记忆系统 — 短期对话 + 长期持久化
"""
import json
import os
from collections import deque
from pathlib import Path


class Memory:
    """
    短期记忆: 最近 N 轮对话（deque，FIFO）
    长期记忆: JSON 文件持久化（跨会话保留）
    """

    def __init__(self, max_short=6, filepath=".bruce_memory.json"):
        self.short = deque(maxlen=max_short)
        self.filepath = filepath
        self.long = self._load()

    def add(self, role: str, content: str):
        self.short.append({"role": role, "content": content})

    def get_context(self) -> list:
        return list(self.short)

    def remember(self, key: str, value: str):
        """存一条长期记忆"""
        self.long[key] = value
        self._save()

    def recall(self, key: str) -> str:
        """读取一条长期记忆"""
        return self.long.get(key, "")

    def recall_all(self) -> dict:
        return dict(self.long)

    def _save(self):
        os.makedirs(os.path.dirname(self.filepath) or ".", exist_ok=True)
        Path(self.filepath).write_text(
            json.dumps(self.long, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )

    def _load(self) -> dict:
        if not os.path.exists(self.filepath):
            return {}
        try:
            return json.loads(Path(self.filepath).read_text(encoding="utf-8"))
        except Exception:
            return {}
