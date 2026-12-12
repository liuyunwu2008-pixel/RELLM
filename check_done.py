import json, sys
path = sys.argv[1]
max_bad = int(sys.argv[2]) if len(sys.argv) > 2 else 0
try:
    d = json.load(open(path, encoding="utf-8"))
    if not d.get("done"):
        sys.exit(1)
except Exception:
    sys.exit(1)

# done=true 时校验最终数据：
# 1) 任一模式无 generated_drug 的分子视为坏数据
# 2) ckpt 已完成但结果 json 缺失的分子视为坏数据（崩溃窗口丢失，需手术重跑）
base = path.rsplit(".ckpt.json", 1)[0]
stem = base.rsplit(".json", 1)[0]
data_by_mode = {}
for mode in ("loose", "strict"):
    try:
        data_by_mode[mode] = json.load(open(f"{stem}_{mode}.json", encoding="utf-8"))
    except Exception:
        print(f"MISSING {stem}_{mode}.json")
        sys.exit(1)

bad = set()
for data in data_by_mode.values():
    for k, v in data.items():
        conv = v.get("retrieval_conversation", []) if isinstance(v, dict) else []
        if not any(isinstance(x, dict) and x.get("generated_drug") for x in conv):
            bad.add(k)
for x in d.get("completed_inputs", []):
    if x not in data_by_mode["loose"] or x not in data_by_mode["strict"]:
        bad.add(x)

if len(bad) > max_bad:
    print(f"BAD {len(bad)} molecules (no generation or missing from results): {sorted(bad)[:5]}")
    sys.exit(1)
sys.exit(0)
