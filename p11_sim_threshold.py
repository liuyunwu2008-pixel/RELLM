"""P1 (review yj.md item 11): similarity-threshold sensitivity of the
retrieval-anchored fallback, zero-LLM.

For every in-loop XR recorded in the 28 settings, compute Tanimoto similarity
to the ORIGINAL INPUT molecule (the similarity the paper reports for case
studies), then report:
  1) the similarity distribution (median, quartiles) per setting,
  2) the fraction of XRs above thresholds 0.3/0.4/0.5/0.6,
  3) fallback-hit rates restricted to XRs above each threshold,
  4) scaffold-retention rate of XRs relative to inputs (Murcko scaffold).
"""
import json
import re
from pathlib import Path

import numpy as np
from rdkit import Chem
from rdkit.Chem import AllChem, DataStructs
from rdkit.Chem.Scaffolds import MurckoScaffold

from review_common import RUN, load_records

OUT = Path("/home/lyw/ellm_mom_20261106/review_experiments")
TASKS = [101, 102, 103, 104, 105, 106, 107, 108,
         201, 202, 203, 204, 205, 206]
MODES = ["loose", "strict"]
THRESHOLDS = [0.3, 0.4, 0.5, 0.6]


def tanimoto(s1, s2):
    m1, m2 = Chem.MolFromSmiles(s1), Chem.MolFromSmiles(s2)
    if m1 is None or m2 is None:
        return None
    return DataStructs.TanimotoSimilarity(
        AllChem.GetMorganFingerprint(m1, 2),
        AllChem.GetMorganFingerprint(m2, 2))


def scaffold(smiles):
    m = Chem.MolFromSmiles(smiles)
    if m is None:
        return None
    try:
        return Chem.MolToSmiles(MurckoScaffold.GetScaffoldForMol(m))
    except Exception:
        return None


report = {}
for t in TASKS:
    for mode in MODES:
        recs = load_records(t, mode)
        sims = []
        fb_sims = []  # input-similarity of fallback-winning XRs
        scaffold_keep = []
        for smi, rec in recs.items():
            sc_in = scaffold(smi)
            conv = rec.get("retrieval_conversation", [])
            for idx, c in enumerate(conv):
                if not isinstance(c, dict):
                    continue
                xr = c.get("retrieval_drug")
                if xr:
                    s = tanimoto(smi, xr.rstrip())
                    if s is not None:
                        sims.append(s)
                        if sc_in and s >= 0.3:
                            scaffold_keep.append(
                                1 if scaffold(xr.rstrip()) == sc_in else 0)
                if c.get("answer") == "True" and idx >= 1:
                    prev = conv[idx - 1] if isinstance(conv[idx - 1], dict) else {}
                    prev_xr = (prev.get("retrieval_drug") or "").rstrip()
                    gd = (c.get("generated_drug") or "").rstrip()
                    if prev_xr and prev_xr == gd:
                        s = tanimoto(smi, prev_xr)
                        if s is not None:
                            fb_sims.append(s)
        arr = np.array(sims) if sims else np.array([])
        thr = {}
        for th in THRESHOLDS:
            if len(arr):
                frac = float(np.mean(arr >= th))
            else:
                frac = None
            fb_above = [1 for s in fb_sims if s >= th]
            fb_all = [1 for s in fb_sims]
            thr[str(th)] = {
                "frac_xr_above": round(100 * frac, 1) if frac is not None else None,
                "fallback_wins_above": sum(fb_above),
                "fallback_wins_total": sum(fb_all),
            }
        report[f"{t}_{mode}"] = {
            "n_xr": len(arr),
            "sim_median": round(float(np.median(arr)), 3) if len(arr) else None,
            "sim_q25": round(float(np.percentile(arr, 25)), 3) if len(arr) else None,
            "sim_q75": round(float(np.percentile(arr, 75)), 3) if len(arr) else None,
            "sim_min": round(float(arr.min()), 3) if len(arr) else None,
            "sim_max": round(float(arr.max()), 3) if len(arr) else None,
            "thresholds": thr,
            "scaffold_retention_above_0.3": (
                round(100 * float(np.mean(scaffold_keep)), 1)
                if scaffold_keep else None),
        }

(OUT / "p11_sim_threshold.json").write_text(
    json.dumps(report, indent=1), encoding="utf-8")
print("saved", OUT / "p11_sim_threshold.json")
for k in ["103_strict", "202_strict", "203_strict", "205_strict"]:
    r = report[k]
    print(k, "| n_xr:", r["n_xr"], "sim_med:", r["sim_median"],
          "| >=0.3:", r["thresholds"]["0.3"]["frac_xr_above"],
          "| FB wins >=0.3:", r["thresholds"]["0.3"]["fallback_wins_above"],
          "/", r["thresholds"]["0.3"]["fallback_wins_total"])
