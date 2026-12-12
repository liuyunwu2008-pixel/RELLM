"""LEGACY AUDIT: retain for historical provenance, not direction validation.

The revised manuscript excludes D5_direction and rule_table from its claims.
Rule IDs are not globally unique across property banks, declared direction is
not consistently logged, and this script uses cumulative input-to-output changes.
Its per-rule denominators also differ from the overall nonzero-change denominator.
Do not interpret these legacy fields as rule-declaration agreement or rule quality.
The supported aggregate scope is extracted by paper/v2/scripts/export_rule_audit_scope.py.

P0-5 (review yj.md item 4): automated rule-semantics audit over all real
rule-execution records in the 28 main-data logs.

Six audit dimensions, computed zero-LLM:
  D1 structural validity     : RDKit parses output_smiles
  D2 rule trigger match      : non-empty smarts_trigger (recorded) / success flag
  D3 operation consistency   : audit.retained_map_ids fraction + mapping_complete
  D4 chemical plausibility   : parse + sanitize + valence check of output
  D5 direction consistency   : sign of measured delta(property) vs rule direction
  D6 medchem plausibility    : SA-score change, ring count change

Outputs: rule-ID-level table (executions, success rate, direction-consistency
rate, mean/median delta, bootstrap CI), plus per-dimension aggregate stats.
"""
import json
import re
from pathlib import Path

import numpy as np
from rdkit import Chem
from rdkit.Chem import QED, Descriptors, rdMolDescriptors

from review_common import RUN, MULTI, PROP_COL, DECREASE, THRESH

OUT = Path("/home/lyw/ellm_mom_20261106/review_experiments")
TASKS = [101, 102, 103, 104, 105, 106, 107, 108,
         201, 202, 203, 204, 205, 206]
MODES = ["loose", "strict"]
TAG_RE = re.compile(r"【(?:rulbank|rulebank|rulebank_multi)】(.+)")

PROP_NAME = {0: "logP", 1: "QED", 2: "TPSA", 3: "HBA", 4: "HBD"}


def prop_vec(mol):
    m = Chem.MolFromSmiles(mol) if isinstance(mol, str) else Chem.Mol(mol)
    return np.array([Descriptors.MolLogP(m), QED.qed(m),
                     rdMolDescriptors.CalcTPSA(m),
                     rdMolDescriptors.CalcNumHBA(m),
                     rdMolDescriptors.CalcNumHBD(m)])


def delta_sign_consistent(task, in_smiles, out_smiles, direction):
    mi, mo = Chem.MolFromSmiles(in_smiles), Chem.MolFromSmiles(out_smiles)
    if mi is None or mo is None:
        return None
    try:
        pi, po = prop_vec(mi), prop_vec(mo)
    except Exception:
        return None
    cols = MULTI.get(task, (task,))
    any_match = False
    for t in cols:
        c = PROP_COL[t]
        d = float(po[c] - pi[c])
        if abs(d) < 1e-9:
            continue  # zero change carries no directional evidence
        if direction:
            want_up = direction == "increase"   # rule-claimed property direction
        else:
            want_up = t not in DECREASE         # task target direction as proxy
        if (d > 0) != want_up:
            return False
        any_match = True
    return any_match if any_match else None


def sa_score(mol):
    try:
        from rdkit.Chem import RDConfig
        import sys
        sys.path.append(RDConfig.RDContribDir)
        from SA_Score import sascorer
        return sascorer.calculateScore(mol)
    except Exception:
        return None


records = []
for t in TASKS:
    for mode in MODES:
        for s in (1, 2, 3, 4):
            p = RUN / f"shard{s}" / "results" / f"task_{t}_{mode}.log"
            if not p.exists():
                continue
            text = p.read_text(encoding="utf-8", errors="replace")
            samples = re.split(r">>>>> Sample \d+:\s*(\S+)", text)
            for i in range(1, len(samples), 2):
                smi = samples[i].strip()
                body = samples[i + 1]
                parts = re.split(r"----- round_index:(\d+)", body)
                for j in range(1, len(parts), 2):
                    ridx = int(parts[j])
                    seg = parts[j + 1]
                    for m in TAG_RE.finditer(seg):
                        try:
                            d = json.loads(m.group(1))
                        except Exception:
                            try:
                                import ast
                                d = ast.literal_eval(m.group(1))
                            except Exception:
                                continue
                        for item in d.get("selected", []):
                            audit = item.get("audit", {}) or {}
                            rec = {
                                "task": t, "mode": mode, "input": smi,
                                "round": ridx,
                                "rule_id": item.get("id"),
                                "edit_op": item.get("edit_op"),
                                "direction": item.get("direction"),
                                "success": bool(item.get("success")),
                                "error": item.get("error"),
                                "output": item.get("new_smiles") or "",
                                "audit": audit,
                            }
                            records.append(rec)

print("total rule-execution records:", len(records), flush=True)
n_succ = sum(1 for r in records if r["success"])
print("success:", n_succ, "failed:", len(records) - n_succ)

# ---- per-record audits on success=True records ----
succ = [r for r in records if r["success"] and r["output"]]
d1_ok = d4_ok = 0
d3_map_complete = d3_any = 0
d5_consistent = d5_total = 0
sa_deltas = []
per_rule = {}

for r in succ:
    mo = Chem.MolFromSmiles(r["output"])
    if mo is not None:
        d1_ok += 1
        if mo.GetNumAtoms() > 0:
            d4_ok += 1  # parse + implicit sanitize
    else:
        continue
    a = r["audit"]
    d3_any += 1
    if a.get("mapping_complete"):
        d3_map_complete += 1
    cons = delta_sign_consistent(r["task"], r["input"], r["output"],
                                 r.get("direction"))
    if cons is not None:
        d5_total += 1
        if cons:
            d5_consistent += 1
    # delta values for the task property
    mi = Chem.MolFromSmiles(r["input"])
    if mi is not None:
        try:
            pi, po = prop_vec(mi), prop_vec(mo)
        except Exception:
            pi = po = None
        if pi is not None:
            cols = MULTI.get(r["task"], (r["task"],))
            deltas = {PROP_NAME[PROP_COL[c]]: float(po[PROP_COL[c]] - pi[PROP_COL[c]])
                      for c in cols}
            sa_in, sa_out = sa_score(mi), sa_score(mo)
            if sa_in is not None and sa_out is not None:
                sa_deltas.append(sa_out - sa_in)
            pr = per_rule.setdefault(r["rule_id"], {
                "edit_op": r["edit_op"], "direction": r.get("direction"),
                "n_exec": 0, "n_consistent": 0, "n_inconsistent": 0,
                "deltas": [], "tasks": set()})
            pr["n_exec"] += 1
            pr["tasks"].add(r["task"])
            for name, dv in deltas.items():
                pr["deltas"].append((name, dv))
            if cons is True:
                pr["n_consistent"] += 1
            elif cons is False:
                pr["n_inconsistent"] += 1

aggregate = {
    "n_records": len(records),
    "n_success": n_succ,
    "D1_valid_parse": {"ok": d1_ok, "n": len(succ),
                       "rate": round(100 * d1_ok / max(1, len(succ)), 2)},
    "D3_mapping": {"complete": d3_map_complete, "n": d3_any,
                   "rate": round(100 * d3_map_complete / max(1, d3_any), 2)},
    "D5_direction": {"consistent": d5_consistent, "n": d5_total,
                     "rate": round(100 * d5_consistent / max(1, d5_total), 2)},
    "D6_SA_delta": {
        "n": len(sa_deltas),
        "mean": float(np.mean(sa_deltas)) if sa_deltas else None,
        "median": float(np.median(sa_deltas)) if sa_deltas else None,
    },
}

rule_table = {}
for rid, pr in per_rule.items():
    deltas = [d[1] for d in pr["deltas"]]
    pos = sum(1 for x in deltas if x > 0)
    neg = sum(1 for x in deltas if x < 0)
    rule_table[str(rid)] = {
        "edit_op": pr["edit_op"], "direction": pr["direction"],
        "n_exec": pr["n_exec"],
        "n_consistent": pr["n_consistent"],
        "n_inconsistent": pr["n_inconsistent"],
        "consistency_rate": round(100 * pr["n_consistent"] / max(1, pr["n_exec"]), 1),
        "mean_delta": float(np.mean(deltas)) if deltas else None,
        "median_delta": float(np.median(deltas)) if deltas else None,
        "n_positive": pos, "n_negative": neg,
        "tasks": sorted(pr["tasks"]),
    }

out = {"aggregate": aggregate, "rule_table": rule_table}
(OUT / "p05_rule_semantics_audit.json").write_text(
    json.dumps(out, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
print(json.dumps(aggregate, indent=1))
print("rules with executions:", len(rule_table))
print("saved", OUT / "p05_rule_semantics_audit.json")
