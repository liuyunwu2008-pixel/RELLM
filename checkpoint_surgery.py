import json, sys
from pathlib import Path

BASE = Path("/home/lyw/ellm_mom_20261106/ellm_run_shards")
# 用法: checkpoint_surgery.py TASK [SHARD] [TAG]；无参数默认 101-104 全分片
# TAG 非空时手术 tag 隔离的结果文件（task_TASK_TAG_*.json），主数据不受影响
TASKS = [sys.argv[1]] if len(sys.argv) > 1 else ["101", "102", "103", "104"]
try:
    ONLY_SHARD = int(sys.argv[2]) if len(sys.argv) > 2 else None
except ValueError:
    ONLY_SHARD = None
TAG = sys.argv[3] if len(sys.argv) > 3 else ""
FSUF = f"_{TAG}" if TAG else ""


def is_failed(v):
    """分子失败 = 无生成记录（与 check_done 判据一致，避免全 False 分子无限重跑循环）。"""
    conv = v.get("retrieval_conversation", []) if isinstance(v, dict) else []
    if not conv:
        return True
    has_gen = any(isinstance(x, dict) and x.get("generated_drug") for x in conv)
    return not has_gen


shards = (ONLY_SHARD,) if ONLY_SHARD else (1, 2, 3, 4)

for task in TASKS:
    for s in shards:
        bad = set()
        keys_by_mode = {}
        for mode in ("loose", "strict"):
            f = BASE / f"shard{s}" / "results" / f"task_{task}{FSUF}_{mode}.json"
            if not f.is_file():
                print(f"task{task} shard{s}: {f.name} missing, skip mode")
                continue
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
            except Exception as e:
                print(f"task{task} shard{s}: {f.name} read fail ({e}), skip mode")
                continue
            keys_by_mode[mode] = set(data.keys())
            for k, v in data.items():
                if is_failed(v):
                    bad.add(k)
        ckpt_path = BASE / f"shard{s}" / "results" / f"task_{task}{FSUF}.json.ckpt.json"
        if not ckpt_path.is_file():
            print(f"task{task} shard{s}: no checkpoint, bad_total={len(bad)}")
            continue
        try:
            d = json.loads(ckpt_path.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"task{task} shard{s}: checkpoint read fail ({e}), skip")
            continue
        # ckpt 已完成但结果 json 缺失的分子 = 崩溃窗口丢失，同样手术重跑
        for x in d.get("completed_inputs", []):
            if x not in keys_by_mode.get("loose", set()) or x not in keys_by_mode.get("strict", set()):
                bad.add(x)
        before = len(d["completed_inputs"])
        removed = [x for x in d["completed_inputs"] if x in bad]
        d["completed_inputs"] = [x for x in d["completed_inputs"] if x not in bad]
        d["completed_count"] = len(d["completed_inputs"])
        if removed:
            d["done"] = False
        tmp = ckpt_path.with_name(ckpt_path.name + ".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(ckpt_path)
        print(f"task{task} shard{s}: removed {len(removed)}/{before}; "
              f"bad_total={len(bad)}; remaining={len(d['completed_inputs'])}; "
              f"done={d.get('done')}")
