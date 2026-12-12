"""训练完成后自动收集 + 统计 + 备份消融臂结果。
用法: python3 collect_arms_results.py [输出目录]
- 统计 armA/noxr/armC（+ 主数据臂 D）在 202/203 loose/strict 的命中率
- 生成 2×2 消融汇总（JSON + markdown）
- 备份全部臂结果文件到 backup_arms_<时间戳>/
成功口径与 analyze_results.py 一致：retrieval_conversation 中任一真实轮 answer == 'True'
（不能用 result==1，初始化占位记录 {'result': i} 会把所有分子误判为成功）。
"""
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

BASE = Path("/home/lyw/ellm_mom_20261106/ellm_run_shards")
TASKS = ["202", "203"]
MODES = ["loose", "strict"]
ARMS = ["armA", "noxr", "armC"]  # 臂 D = 主数据（无 tag）

TIME = datetime.now().strftime("%Y%m%d_%H%M")
OUTDIR = Path(sys.argv[1]) if len(sys.argv) > 1 else BASE / f"backup_arms_{TIME}"
SUMMARY = OUTDIR / "arms_summary.json"
MD = OUTDIR / "arms_summary.md"


def hit_stats(path):
    if not path.is_file():
        return {"total": None, "success": None, "rate": None}
    data = json.loads(path.read_text(encoding="utf-8"))
    n_ok = 0
    for v in data.values():
        conv = v.get("retrieval_conversation", []) if isinstance(v, dict) else []
        # 注意：不能用 result==1 —— conversation 初始化时含占位记录 {'result': i}，
        # 会把所有分子误判为成功。成功判据 = 任一真实轮 answer == 'True'
        if any(isinstance(x, dict) and str(x.get("answer")).strip().lower() == "true"
               for x in conv):
            n_ok += 1
    total = len(data)
    return {"total": total, "success": n_ok,
            "rate": round(n_ok / total * 100, 1) if total else 0.0}


def main():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    summary = {}
    rows = []

    for task in TASKS:
        for mode in MODES:
            row = {"task": task, "mode": mode}
            for arm in ARMS + ["main"]:
                key = f"{task}_{mode}_{arm}"
                f = BASE / "shard1" / "results" / (
                    f"task_{task}_{arm}_{mode}.json" if arm != "main"
                    else f"task_{task}_{mode}.json")
                # 跨分片聚合统计
                agg = {"total": 0, "success": 0}
                n_files = 0
                for s in (1, 2, 3, 4):
                    fp = BASE / f"shard{s}" / "results" / (
                        f"task_{task}_{arm}_{mode}.json" if arm != "main"
                        else f"task_{task}_{mode}.json")
                    st = hit_stats(fp)
                    if st["total"] is not None:
                        agg["total"] += st["total"]
                        agg["success"] += st["success"]
                        n_files += 1
                if n_files:
                    agg["rate"] = round(agg["success"] / agg["total"] * 100, 1) if agg["total"] else 0.0
                else:
                    agg["rate"] = None
                agg["files"] = n_files
                row[arm] = agg
                summary[key] = agg
            rows.append(row)

    # 2×2 消融表（臂 A×B 为 fix_mol 维度，B×D / A×C 为 XR 维度）
    lines = ["# 2x2 ablation summary (generated automatically)",
             f"# time: {TIME}",
             "",
             "| Task | Mode | A (first-cand, no XR) | B (full-eval, no XR) | C (first-cand, +XR) | D (full-eval, +XR) |",
             "|---|---|---|---|---|---|"]
    for r in rows:
        cells = [f"{r['task']}", f"{r['mode']}"]
        for arm in ["armA", "noxr", "armC", "main"]:
            st = r[arm]
            cells.append(f"{st['rate']} ({st['success']}/{st['total']}, {st['files']}f)")
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")
    lines.append("臂定义: A = --fix_mol 0 + ELLM_XR_FALLBACK=0（原框架行为/同后端基线）")
    lines.append("        B = 全候选评估 + 无兜底（仅 fix_mol 修复）")
    lines.append("        C = --fix_mol 0 + 兜底（仅 XR 兜底）")
    lines.append("        D = 全候选评估 + 兜底（完整修复，主矩阵数据）")
    MD.write_text("\n".join(lines), encoding="utf-8")
    SUMMARY.write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")

    # 备份各臂结果文件
    n_backup = 0
    for task in TASKS:
        for s in (1, 2, 3, 4):
            resdir = BASE / f"shard{s}" / "results"
            for arm in ARMS:
                for mode in MODES:
                    f = resdir / f"task_{task}_{arm}_{mode}.json"
                    if f.is_file():
                        shutil.copy2(f, OUTDIR / f.name)
                        n_backup += 1
                ck = resdir / f"task_{task}_{arm}.json.ckpt.json"
                if ck.is_file():
                    shutil.copy2(ck, OUTDIR / ck.name)
                    n_backup += 1
    print(f"backed up {n_backup} files to {OUTDIR}")
    print(f"summary -> {SUMMARY}")
    print(MD.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
