"""103/107 重跑手术：删除"无任何轮评估通过（answer=True）"的失败分子，done 重置。
用法: surgery_failed_rerun.py TASK [SHARD]
"""
import json, sys
from pathlib import Path

BASE = Path("/home/lyw/ellm_mom_20261106/ellm_run_shards")
TASK = sys.argv[1]
shards = [int(sys.argv[2])] if len(sys.argv) > 2 else [1, 2, 3, 4]


def is_failed(v):
    conv = v.get("retrieval_conversation", []) if isinstance(v, dict) else []
    return not any(isinstance(x, dict) and x.get("answer") == "True" for x in conv)


for s in shards:
    bad = set()
    for mode in ("loose", "strict"):
        f = BASE / f"shard{s}" / "results" / f"task_{TASK}_{mode}.json"
        if not f.is_file():
            print(f"task{TASK} shard{s}: {f.name} missing, skip")
            continue
        data = json.loads(f.read_text(encoding="utf-8"))
        for k, v in data.items():
            if is_failed(v):
                bad.add(k)
    ckpt_path = BASE / f"shard{s}" / "results" / f"task_{TASK}.json.ckpt.json"
    d = json.loads(ckpt_path.read_text(encoding="utf-8"))
    before = len(d["completed_inputs"])
    removed = [x for x in d["completed_inputs"] if x in bad]
    d["completed_inputs"] = [x for x in d["completed_inputs"] if x not in bad]
    d["completed_count"] = len(d["completed_inputs"])
    if removed:
        d["done"] = False
    tmp = ckpt_path.with_name(ckpt_path.name + ".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(ckpt_path)
    print(f"task{TASK} shard{s}: removed {len(removed)}/{before}; remaining={len(d['completed_inputs'])}; done={d.get('done')}")
