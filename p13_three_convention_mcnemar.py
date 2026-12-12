"""P0-2 zero-cost strengthening: A-vs-D McNemar under all three evaluation
conventions (B: both Kekulized, C: both aromatic), to decouple the causal
claim of the acceptance repair from the evaluator convention.

Reuses the fixed-candidate-pool replay of p04 (cond semantics = real-run pool
behavior) and recomputes per-molecule A/D strategy hits under conventions B
and C, then runs paired McNemar tests.
"""
import json
from pathlib import Path

import numpy as np

import p04_replay_abcd as p4

OUT = Path("/home/lyw/ellm_mom_20261106/review_experiments")
TASKS = [101, 102, 103, 104, 105, 106, 107, 108,
         201, 202, 203, 204, 205, 206]
MODES = ["loose", "strict"]


def per_molecule(task, mode, convention, xr_mode="cond"):
    per_mol, _ = p4.per_molecule_pools(task, mode)
    hits = {}
    for smi, v in per_mol.items():
        h, _, _ = p4.replay_molecule(task, mode, smi, v.get("edits", {}),
                                     v.get("rrec", {}), convention, xr_mode)
        hits[smi] = h
    return hits


report = {}
for conv in ["B", "C"]:
    for t in TASKS:
        for mode in MODES:
            key = f"{t}_{mode}"
            hits = per_molecule(t, mode, conv)
            a = [h["A"] for h in hits.values()]
            d = [h["D"] for h in hits.values()]
            mc = p4.mcnemar(a, d)
            report.setdefault(conv, {})[key] = {
                "replay_A": int(sum(a)), "replay_D": int(sum(d)),
                "A_rate": round(100 * np.mean(a), 1),
                "D_rate": round(100 * np.mean(d), 1),
                "mcnemar_A_vs_D": mc,
            }
            print(f"{conv} {key}: A={100*np.mean(a):5.1f} D={100*np.mean(d):5.1f} "
                  f"c={mc['c']} p={mc['p']}", flush=True)

(OUT / "p13_three_convention_mcnemar.json").write_text(
    json.dumps(report, indent=1), encoding="utf-8")
print("saved", OUT / "p13_three_convention_mcnemar.json")

# summary: significant settings per convention
for conv in ["B", "C"]:
    sig = [k for k, v in report[conv].items()
           if v["mcnemar_A_vs_D"]["p"] is not None and v["mcnemar_A_vs_D"]["p"] < 0.05]
    print(f"convention {conv}: significant settings {len(sig)}/28")
