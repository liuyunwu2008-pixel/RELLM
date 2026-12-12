"""给 checkpoint_surgery.py 加可选 tag 参数（第 3 个），隔离消融臂的 ckpt。"""
import io, sys

path = sys.argv[1] if len(sys.argv) > 1 else 'checkpoint_surgery.py'
s = io.open(path, encoding='utf-8').read()

old = '''# 用法: checkpoint_surgery.py TASK [SHARD]；无参数默认 101-104 全分片
TASKS = [sys.argv[1]] if len(sys.argv) > 1 else ["101", "102", "103", "104"]
try:
    ONLY_SHARD = int(sys.argv[2]) if len(sys.argv) > 2 else None
except ValueError:
    ONLY_SHARD = None'''
new = '''# 用法: checkpoint_surgery.py TASK [SHARD] [TAG]；无参数默认 101-104 全分片
# TAG 非空时手术 tag 隔离的结果文件（task_TASK_TAG_*.json），主数据不受影响
TASKS = [sys.argv[1]] if len(sys.argv) > 1 else ["101", "102", "103", "104"]
try:
    ONLY_SHARD = int(sys.argv[2]) if len(sys.argv) > 2 else None
except ValueError:
    ONLY_SHARD = None
TAG = sys.argv[3] if len(sys.argv) > 3 else ""
FSUF = f"_{TAG}" if TAG else ""'''
assert old in s
s = s.replace(old, new)

s = s.replace(
    'f = BASE / f"shard{s}" / "results" / f"task_{task}_{mode}.json"',
    'f = BASE / f"shard{s}" / "results" / f"task_{task}_{mode}{FSUF}.json"')
s = s.replace(
    'ckpt_path = BASE / f"shard{s}" / "results" / f"task_{task}.json.ckpt.json"',
    'ckpt_path = BASE / f"shard{s}" / "results" / f"task_{task}{FSUF}.json.ckpt.json"')

io.open(path, 'w', encoding='utf-8').write(s)
print('tag support added to', path)
