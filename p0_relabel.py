# -*- coding: utf-8 -*-
"""
P0 re-analysis: success-label relabeling for all 28 settings (14 tasks x loose/strict).

Zero LLM calls. Read-only on record data.

Three calibers for property deltas (x_out vs ORIGINAL input):
  A  "pipeline"  : input Kekulized, output raw aromatic  (exactly replicates
                   utils/process_drug_utils/moledit_evaltool.py evaluate_molecule)
  B  "symmetric-kekulize": Kekulize BOTH input and output
  C  "symmetric-aromatic": no Kekulize on either side (standard RDKit)

Plus a diagnostic: does the recorded answer reproduce when the asymmetric
evaluator is applied against the PREVIOUS round's generated_drug (round-local
reference) instead of the original input?

Directions/thresholds follow the upstream code (moledit_evaltool.py):
  101 logP dec (0/0.5)   102 logP inc (0/0.5)   103 QED inc (0/0.1)  104 QED dec (0/0.1)
  105 TPSA dec (0/10)    106 TPSA inc (0/10)    107 HBA inc (0/1)    108 HBD inc (0/1)
  201 logP dec + HBA inc (0,0 / 0.5,1)   202 logP inc + HBA inc
  203 logP dec + HBD inc                 204 logP inc + HBD inc
  205 logP dec + TPSA dec (0,0 / 0.5,10) 206 logP dec + TPSA inc
Note: paper Table 1 lists 104 strict Delta=1 while the code uses 0.1; code wins.
"""

import json
import os
import statistics
import sys

from rdkit import Chem
from rdkit.Chem import Descriptors

RESULT_DIR_TMPL = "/home/lyw/ellm_mom_20261106/ellm_run_shards/shard{sh}/results"
SHARDS = [1, 2, 3, 4]
OUT_JSON = "/home/lyw/ellm_mom_20261106/p0_relabel_out.json"

props = ["MolLogP", "qed", "TPSA", "NumHAcceptors", "NumHDonors"]
prop_pred = []
for n, func in Descriptors.descList:
    if n.split("_")[-1] in props:
        prop_pred.append((n, func))
prop2func = dict(prop_pred)
assert "MolLogP" in prop2func and "qed" in prop2func and "TPSA" in prop2func \
    and "NumHAcceptors" in prop2func and "NumHDonors" in prop2func

TASKS = list(range(101, 109)) + list(range(201, 207))
CONSTRAINTS = ["loose", "strict"]

# task -> (loose_thresholds, strict_thresholds)   (exact copy of task2threshold_list)
TASK2THRESHOLD = {
    101: [[0], [0.5]], 102: [[0], [0.5]], 103: [[0], [0.1]], 104: [[0], [0.1]],
    105: [[0], [10]], 106: [[0], [10]], 107: [[0], [1]], 108: [[0], [1]],
    201: [[0, 0], [0.5, 1]], 202: [[0, 0], [0.5, 1]], 203: [[0, 0], [0.5, 1]],
    204: [[0, 0], [0.5, 1]], 205: [[0, 0], [0.5, 10]], 206: [[0, 0], [0.5, 10]],
}

LOGP = "MolLogP"
QED = "qed"
TPSA = "TPSA"
HBA = "NumHAcceptors"
HBD = "NumHDonors"

# (prop, direction) per task — exact copy of evaluate_molecule branch logic
PROPS_DIRS = {
    101: [(LOGP, "dec")], 102: [(LOGP, "inc")], 103: [(QED, "inc")], 104: [(QED, "dec")],
    105: [(TPSA, "dec")], 106: [(TPSA, "inc")], 107: [(HBA, "inc")], 108: [(HBD, "inc")],
    201: [(LOGP, "dec"), (HBA, "inc")], 202: [(LOGP, "inc"), (HBA, "inc")],
    203: [(LOGP, "dec"), (HBD, "inc")], 204: [(LOGP, "inc"), (HBD, "inc")],
    205: [(LOGP, "dec"), (TPSA, "dec")], 206: [(LOGP, "dec"), (TPSA, "inc")],
}

# Published ELLM-MOM (gpt3.5-turbo) column of paper v2.md Table 1 (quoted baselines)
PAPER_BASELINE = {
    101: {"loose": 95.60, "strict": 89.10},
    102: {"loose": 99.20, "strict": 99.10},
    103: {"loose": 52.90, "strict": 21.50},
    104: {"loose": 99.30, "strict": 95.40},
    105: {"loose": 59.50, "strict": 38.10},
    106: {"loose": 99.50, "strict": 99.50},
    107: {"loose": 99.10, "strict": 98.70},
    108: {"loose": 96.30, "strict": 87.90},
    201: {"loose": 91.20, "strict": 86.20},
    202: {"loose": 84.60, "strict": 57.60},
    203: {"loose": 76.80, "strict": 72.70},
    204: {"loose": 82.80, "strict": 51.60},
    205: {"loose": 14.60, "strict": 9.20},
    206: {"loose": 82.10, "strict": 74.70},
}

# RELLM column of paper v2.md Table 1 (the old labels) — used to verify the
# recorded answers reproduce the published values
PAPER_RELLM = {
    101: {"loose": 97.5, "strict": 95.5},
    102: {"loose": 99.5, "strict": 99.0},
    103: {"loose": 78.5, "strict": 38.5},
    104: {"loose": 99.5, "strict": 99.5},
    105: {"loose": 93.5, "strict": 80.0},
    106: {"loose": 100.0, "strict": 100.0},
    107: {"loose": 100.0, "strict": 100.0},
    108: {"loose": 99.5, "strict": 92.0},
    201: {"loose": 99.5, "strict": 99.5},
    202: {"loose": 100.0, "strict": 99.5},
    203: {"loose": 100.0, "strict": 99.0},
    204: {"loose": 99.5, "strict": 96.0},
    205: {"loose": 30.5, "strict": 15.0},
    206: {"loose": 99.5, "strict": 99.5},
}


def compute_props(smiles, kekulize=False):
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return None
    if kekulize:
        try:
            Chem.Kekulize(mol)
        except Exception:
            return None
    res = {}
    for pname, fn in prop2func.items():
        try:
            res[pname] = fn(mol)
        except Exception:
            res[pname] = None
    return res


def judge(input_props, output_props, task, thr_list):
    """Exact success semantics of evaluate_molecule (direction + threshold)."""
    if input_props is None or output_props is None:
        return False
    for (prop, direc), thr in zip(PROPS_DIRS[task], thr_list):
        base = input_props.get(prop)
        newv = output_props.get(prop)
        if base is None or newv is None:
            return False
        delta = newv - base
        if direc == "inc":
            if not (delta > thr):
                return False
        else:  # dec
            if not (delta < -thr):
                return False
    return True


def load_setting(task, constraint):
    merged = {}
    for sh in SHARDS:
        path = os.path.join(RESULT_DIR_TMPL.format(sh=sh), f"task_{task}_{constraint}.json")
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        for k, v in d.items():
            if k in merged:
                raise RuntimeError(f"duplicate input SMILES across shards: {k}")
            merged[k] = v
    return merged


def get_x_out(record):
    """Last round with answer=='True' -> its generated_drug; None if no success.
    Also returns (conv_index_of_success, previous_round_generated_drug)."""
    conv = record.get("retrieval_conversation") or []
    best = None
    prev = None
    for i, entry in enumerate(conv):
        if str(entry.get("answer", "")).strip() == "True" and entry.get("generated_drug"):
            best = (i, entry["generated_drug"])
        if best is None and entry.get("generated_drug"):
            prev = entry["generated_drug"]
    if best is None:
        return None, None, None
    i, x_out = best
    # previous round's generated drug (round-local reference used for generation
    # from round 2 onward); for a round-1 success this is the original input.
    s0 = None
    if i >= 1:
        for j in range(i - 1, -1, -1):
            if conv[j].get("generated_drug"):
                s0 = conv[j]["generated_drug"]
                break
    return x_out, i, s0


def logp_bucket(delta, thr):
    if delta is None:
        return "no-logp"
    if delta < 0:
        return "reversed"
    if delta < thr:
        return "in-band"
    return "ok"


def main():
    report = {"method": {}, "settings": {}, "per_molecule": {}}
    report["method"] = {
        "caliber_A": "pipeline asymmetric: Chem.Kekulize(input) only, output raw (replicates utils/process_drug_utils/moledit_evaltool.py)",
        "caliber_B": "symmetric kekulize: Kekulize(input) and Kekulize(output)",
        "caliber_C": "symmetric aromatic: no Kekulize on either side (standard RDKit)",
        "directions": {str(t): PROPS_DIRS[t] for t in TASKS},
        "thresholds": {str(t): TASK2THRESHOLD[t] for t in TASKS},
        "rdkit_version": None,
    }
    try:
        from rdkit import rdBase
        report["method"]["rdkit_version"] = rdBase.rdkitVersion
    except Exception:
        pass

    for task in TASKS:
        for constraint in CONSTRAINTS:
            setting = f"{task}_{constraint}"
            thr_list = TASK2THRESHOLD[task][0 if constraint == "loose" else 1]
            data = load_setting(task, constraint)
            n_total = len(data)
            n_recorded = 0
            n_recorded_no_smiles = 0
            okA = okB = okC = 0
            reproA = 0          # recorded successes reproduced by caliber A (vs original input)
            reproInter = 0      # recorded successes reproduced by asymmetric eval vs prev-round molecule
            n_succ_with_smiles = 0
            logp_idx = [i for i, (p, d) in enumerate(PROPS_DIRS[task]) if p == LOGP]
            stats = {"A_delta_logp": [], "B_delta_logp": [], "C_delta_logp": [],
                     "C_reversed": 0, "C_inband": 0, "C_ok": 0,
                     "B_reversed": 0, "B_inband": 0, "B_ok": 0,
                     "A_reversed": 0, "A_inband": 0, "A_ok": 0}
            pm = []
            for inp, record in data.items():
                x_out, idx, s0 = get_x_out(record)
                recorded = x_out is not None
                row = {"input": inp, "recorded_success": recorded}
                if recorded:
                    n_recorded += 1
                if x_out is None:
                    pm.append(row)
                    continue
                n_succ_with_smiles += 1
                row["x_out"] = x_out
                row["success_round_idx"] = idx
                row["prev_round_ref"] = s0
                # ---- calibers ----
                pA_in = compute_props(inp, kekulize=True)
                pA_out = compute_props(x_out, kekulize=False)
                vA = judge(pA_in, pA_out, task, thr_list)
                pB_in = compute_props(inp, kekulize=True)
                pB_out = compute_props(x_out, kekulize=True)
                vB = judge(pB_in, pB_out, task, thr_list)
                pC_in = compute_props(inp, kekulize=False)
                pC_out = compute_props(x_out, kekulize=False)
                vC = judge(pC_in, pC_out, task, thr_list)
                row["A_valid"] = vA
                row["B_valid"] = vB
                row["C_valid"] = vC
                if vA:
                    okA += 1
                    reproA += 1
                if vB:
                    okB += 1
                if vC:
                    okC += 1
                # ---- intermediate-reference diagnostic ----
                if s0 is not None:
                    pS_in = compute_props(s0, kekulize=True)
                    pS_out = compute_props(x_out, kekulize=False)
                    vS = judge(pS_in, pS_out, task, thr_list)
                    row["vs_prev_round_asym"] = vS
                    if vS:
                        reproInter += 1
                # ---- logP buckets among recorded successes ----
                if logp_idx:
                    thr_logp = thr_list[logp_idx[0]]
                    for tag, p_in, p_out in (("A", pA_in, pA_out), ("B", pB_in, pB_out), ("C", pC_in, pC_out)):
                        if p_in is not None and p_out is not None \
                                and p_in.get(LOGP) is not None and p_out.get(LOGP) is not None:
                            d = p_out[LOGP] - p_in[LOGP]
                            stats[f"{tag}_delta_logp"].append(d)
                            b = logp_bucket(d, thr_logp)
                            if b == "reversed":
                                stats[f"{tag}_reversed"] += 1
                            elif b == "in-band":
                                stats[f"{tag}_inband"] += 1
                            elif b == "ok":
                                stats[f"{tag}_ok"] += 1
                pm.append(row)
            pct = lambda c: round(100.0 * c / n_total, 1) if n_total else 0.0
            med = lambda l: round(statistics.median(l), 3) if l else None
            setting_row = {
                "task": task,
                "constraint": constraint,
                "n_total": n_total,
                "n_recorded": n_recorded,
                "recorded_pct": pct(n_recorded),
                "paper_value": PAPER_RELLM[task][constraint],
                "paper_baseline": PAPER_BASELINE[task][constraint],
                "A_valid": okA, "A_pct": pct(okA),
                "B_valid": okB, "B_pct": pct(okB),
                "C_valid": okC, "C_pct": pct(okC),
                "A_repro_of_recorded": reproA,
                "intermediate_repro_of_recorded": reproInter,
                "n_recorded_with_smiles": n_succ_with_smiles,
                "C_logp_median_delta_among_recorded": med(stats["C_delta_logp"]),
                "C_reversed": stats["C_reversed"], "C_inband": stats["C_inband"], "C_ok": stats["C_ok"],
                "B_reversed": stats["B_reversed"], "B_inband": stats["B_inband"], "B_ok": stats["B_ok"],
                "A_reversed": stats["A_reversed"], "A_inband": stats["A_inband"], "A_ok": stats["A_ok"],
            }
            report["settings"][setting] = setting_row
            report["per_molecule"][setting] = pm
            print(setting, "total", n_total, "recorded", n_recorded,
                  "A", okA, pct(okA), "B", okB, pct(okB), "C", okC, pct(okC),
                  "reproA", reproA, "reproInter", reproInter)

    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print("wrote", OUT_JSON)


if __name__ == "__main__":
    main()
