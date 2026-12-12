"""P1 (review yj.md item 12): measured LLM cost and runtime statistics.

Sources:
  calls_*.jsonl per shard/task (input/output tokens per LLM call, recorded
  via ELLM_CALL_COUNTER); run.log.gz timestamps for wall-clock per molecule.
"""
import gzip
import json
import re
from pathlib import Path

import numpy as np

from review_common import RUN

OUT = Path("/home/lyw/ellm_mom_20261106/review_experiments")

# collect calls files
calls_files = sorted(RUN.glob("calls_*.jsonl"))
print("calls files:", len(calls_files))

total_in = total_out = total_calls = 0
per_file = {}
models = set()
for f in calls_files:
    n_in = n_out = n_calls = 0
    with open(f, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                d = json.loads(line)
            except Exception:
                continue
            n_calls += 1
            n_in += int(d.get("input_tokens", 0) or 0)
            n_out += int(d.get("output_tokens", 0) or 0)
            models.add(d.get("model"))
    per_file[f.name] = {"calls": n_calls, "input_tokens": n_in,
                        "output_tokens": n_out}
    total_in += n_in
    total_out += n_out
    total_calls += n_calls

print("models:", models)
print(f"total calls={total_calls} input={total_in/1e6:.2f}M output={total_out/1e6:.2f}M")

# ---- wall-clock per shard-run from run.log.gz first/last timestamps ----
TS_RE = re.compile(r"\[(\d{2}:\d{2}:\d{2})\]")


def to_sec(h, m, s):
    return h * 3600 + m * 60 + s


def span_seconds(runlog_path):
    """Wall-clock span of one run log (first to last timestamp)."""
    first = last = None
    with gzip.open(runlog_path, "rt", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            m = TS_RE.match(line)
            if not m:
                continue
            h, mi, s = map(int, m.group(1).split(":"))
            t = to_sec(h, mi, s)
            if first is None:
                first = t
            last = t
    if first is None or last is None:
        return None
    return max(last - first, 0)


spans = []
for f in sorted(RUN.glob("task_*_shard*.run.log.gz")):
    try:
        sp = span_seconds(f)
    except Exception as e:
        print("skip", f.name, e)
        continue
    if sp is not None:
        spans.append((f.name, sp))

total_span = sum(s for _, s in spans)
stats = {
    "n_run_logs": len(spans),
    "total_wallclock_hours": round(total_span / 3600, 1),
    "median_log_hours": round(float(np.median([s for _, s in spans])) / 3600, 2)
    if spans else None,
    "note": "sum of per-shard run-log wall-clock spans (parallel shards overlap, "
            "so the total overstates serial time)",
}

def group_prefix(name):
    for pre in ["calls_task_", "calls_arm_", "calls_repair_", "calls_v2_task_",
                "calls_rerun_", "calls_evC", "calls_evCA"]:
        if name.startswith(pre):
            return pre.rstrip("_")
    return "other"


grouped = {}
for name, v in per_file.items():
    g = grouped.setdefault(group_prefix(name), {
        "calls": 0, "input_tokens": 0, "output_tokens": 0})
    g["calls"] += v["calls"]
    g["input_tokens"] += v["input_tokens"]
    g["output_tokens"] += v["output_tokens"]

out = {
    "calls": {
        "total_calls": total_calls,
        "total_input_tokens": total_in,
        "total_output_tokens": total_out,
        "total_tokens": total_in + total_out,
        "models": sorted(str(m) for m in models),
        "by_group": grouped,
    },
    "wallclock_per_molecule": stats,
    "note": "API cost: multiply tokens by provider unit price; pricing not "
            "recorded in logs (polarhub relay).",
}
(OUT / "p12_cost_stats.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print(json.dumps({k: v for k, v in out.items() if k != "per_file"}, indent=1)[:1200])
print("saved", OUT / "p12_cost_stats.json")
