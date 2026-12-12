"""断点续训检查点：每完成一个分子后原子化写入进度，启动时优先恢复。

与原有的日志解析式续跑（process_log_file）并存：检查点存在且任务匹配时
以检查点为准，否则回退到日志解析。写入采用临时文件+原子替换，进程在
任意时刻被杀都不会留下半写文件。
"""
import json
import os
from pathlib import Path


class RunCheckpoint:
    def __init__(self, path):
        self.path = Path(path)
        self.data = {"task": None, "completed_count": 0, "completed_inputs": [], "done": False}

    @classmethod
    def load(cls, path):
        checkpoint = cls(path)
        if checkpoint.path.is_file():
            try:
                saved = json.loads(checkpoint.path.read_text(encoding="utf-8"))
                if isinstance(saved, dict):
                    checkpoint.data.update({k: saved[k] for k in checkpoint.data if k in saved})
            except Exception:
                pass  # 损坏的检查点按不存在处理，回退到日志解析续跑
        return checkpoint

    def matches(self, task):
        return self.data.get("task") == task

    def reset(self, task):
        self.data = {"task": task, "completed_count": 0, "completed_inputs": [], "done": False}
        self._write()

    def record(self, input_smiles):
        if input_smiles not in self.data["completed_inputs"]:
            self.data["completed_inputs"].append(input_smiles)
        self.data["completed_count"] = len(self.data["completed_inputs"])
        self._write()

    def mark_done(self):
        self.data["done"] = True
        self._write()

    def _write(self):
        temporary = self.path.with_name(self.path.name + ".tmp")
        with open(temporary, "w", encoding="utf-8") as f:
            f.write(json.dumps(self.data, ensure_ascii=False, indent=2))
            f.flush()
            os.fsync(f.fileno())
        temporary.replace(self.path)
