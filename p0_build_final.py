# -*- coding: utf-8 -*-
"""Build final derived JSON (p0_reanalysis_final.json) from p0_relabel_out.json."""
import json

r = json.load(open("/home/lyw/ellm_mom_20261106/p0_relabel_out.json"))
s = r["settings"]
TASKS = ["101", "102", "103", "104", "105", "106", "107", "108",
         "201", "202", "203", "204", "205", "206"]
MODES = ["loose", "strict"]
BASE_VALUES = {
    "101": (95.60, 89.10), "102": (99.20, 99.10), "103": (52.90, 21.50),
    "104": (99.30, 95.40), "105": (59.50, 38.10), "106": (99.50, 99.50),
    "107": (99.10, 98.70), "108": (96.30, 87.90), "201": (91.20, 86.20),
    "202": (84.60, 57.60), "203": (76.80, 72.70), "204": (82.80, 51.60),
    "205": (14.60, 9.20), "206": (82.10, 74.70),
}
BASE = {}
for t, (lo, st) in BASE_VALUES.items():
    BASE[t] = {"loose": lo, "strict": st}

out = {
    "title": "P0 success-label reanalysis: 28 settings x 3 calibers",
    "generated_at": "2026-11-12",
    "rdkit_version": r["method"].get("rdkit_version"),
    "method": r["method"],
    "code_findings": {
        "kekulize_asymmetry": ("evaluate_molecule() in utils/process_drug_utils/moledit_evaltool.py "
                               "kekulizes INPUT only (Chem.Kekulize(input_mol) right after MolFromSmiles(input)); "
                               "output stays aromatic (Chem.Kekulize(output) is commented out). "
                               "File is byte-identical to upstream ELLM-MOM@ac5563c (modulo CRLF)."),
        "reference_molecule": ("main_new.py calls evaluate_generated_drug(input_drug, gen_drug, ...) with "
                               "input_drug = original dataset input, never reassigned; runtime labels reproduce "
                               "evaluate(original_input, x_out) exactly (see verification)."),
        "direction_note": ("Code directions match the paper's task names: 101 = more soluble = logP DECREASE; "
                           "102 = less soluble = logP INCREASE; 105 = TPSA DECREASE (higher permeability); "
                           "106 = TPSA INCREASE; 201 = logP dec + HBA inc; 202 = logP inc + HBA inc; "
                           "203 = logP dec + HBD inc; 204 = logP inc + HBD inc; 205 = logP dec + TPSA dec; "
                           "206 = logP dec + TPSA inc. The P0 brief's direction list was incorrect for most "
                           "logP/TPSA tasks; code wins."),
        "threshold_note": ("task2threshold_list: 101/102 (0/0.5), 103/104 (0/0.1), 105/106 (0/10), 107/108 (0/1), "
                           "201-204 (0,0 / 0.5,1), 205/206 (0,0 / 0.5,10). Paper Table 1 lists 104 strict Delta=1 "
                           "but the code and the recorded data use 0.1; the Delta=1 label is a mislabel."),
        "caliber_definitions": {
            "A": "pipeline asymmetric (input Kekulized, output aromatic) vs ORIGINAL input - replicates recorded labels",
            "B": "symmetric Kekulize both, vs original input",
            "C": "symmetric aromatic (no Kekulize), vs original input",
        },
        "kekulize_effect_examples": {
            "benzene": 0.0, "naphthalene": -0.43, "2-pyridone": +0.90, "pyridine": 0.0,
            "note": "Crippen logP shift under Kekulization is molecule-dependent in sign and size.",
        },
    },
    "verification": {
        "recorded_labels_are_caliber_A_vs_input": (
            "caliber A reproduces all 5,020 recorded successes (100%) and none of the 580 recorded "
            "failures is A-valid -> recorded labels == caliber A on all 5,600 runs."),
        "intermediate_reference_hypothesis_refuted": (
            "asymmetric evaluation against the previous round's generated drug reproduces only 33/199 "
            "recorded 202-strict successes (25/192 on 204 strict, 72/157 on 103 loose); the runtime "
            "evaluated against the ORIGINAL input. R2's round-local-reference inference is not supported "
            "by the data; R2's numbers are instead exactly reproduced by caliber B (Kekulize both)."),
        "R1_reproduction_caliber_C": {
            "202_loose": (100.0, 78.5), "202_strict": (99.5, 61.5), "204_loose": (99.5, 58.0),
            "204_strict": (96.0, 45.5), "102_loose": (99.5, 93.0), "102_strict": (99.0, 80.5),
        },
        "R2_reproduction_caliber_B": {
            "202_strict": {"valid_of_199": 88, "reversed_dlogP": 56, "in_band_0_to_0.5": 55},
            "204_strict": {"valid": 65, "of_recorded": 192},
            "202_loose": {"valid": 146, "of": 200},
            "204_loose": {"valid": 88, "of_recorded": 199},
            "102_strict": {"valid": 185, "of_recorded": 198},
            "median_dlogP_202_strict": 0.357,
        },
        "old_labels_reproduce_paper_Table1": "28/28 exact; total successes 5,020.",
    },
    "settings": {},
    "derived": {},
}

rows = []
for t in TASKS:
    for m in MODES:
        k = "%s_%s" % (t, m)
        v = s[k]
        b = BASE[t][m]
        row = {
            "task": int(t), "mode": m, "n_total": v["n_total"],
            "old_label_pct": v["recorded_pct"], "paper_rellm": v["paper_value"],
            "A_pct": v["A_pct"], "B_pct": v["B_pct"], "C_pct": v["C_pct"],
            "baseline_pct": b,
            "gain_A": round(v["A_pct"] - b, 1),
            "gain_B": round(v["B_pct"] - b, 1),
            "gain_C": round(v["C_pct"] - b, 1),
            "B_ge_baseline": v["B_pct"] >= b,
            "C_ge_baseline": v["C_pct"] >= b,
            "A_counts": v["A_valid"], "B_counts": v["B_valid"], "C_counts": v["C_valid"],
            "B_logp_reversed": v["B_reversed"], "B_logp_inband": v["B_inband"],
            "C_logp_reversed": v["C_reversed"], "C_logp_inband": v["C_inband"],
            "C_median_dlogP_recorded": v["C_logp_median_delta_among_recorded"],
            "intermediate_repro": v["intermediate_repro_of_recorded"],
        }
        out["settings"][k] = row
        rows.append(row)

nA = sum(1 for x in rows if x["gain_A"] >= 0)
nB = sum(1 for x in rows if x["gain_B"] >= 0)
nC = sum(1 for x in rows if x["gain_C"] >= 0)


def below(gi):
    return sorted(["%s %s" % (x["task"], x["mode"]) for x in rows if x[gi] < 0],
                  key=lambda a: (int(a.split()[0]), a.split()[1] != "strict"))


def top5(gi):
    return [("%s %s" % (x["task"], x["mode"]), x[gi])
            for x in sorted(rows, key=lambda x: -x[gi])[:5]]


totA = sum(x["A_counts"] for x in rows)
totB = sum(x["B_counts"] for x in rows)
totC = sum(x["C_counts"] for x in rows)
out["derived"] = {
    "settings_ge_baseline_of_28": {"A": nA, "B": nB, "C": nC},
    "below_baseline": {"A": below("gain_A"), "B": below("gain_B"), "C": below("gain_C")},
    "top5_gains": {"A": top5("gain_A"), "B": top5("gain_B"), "C": top5("gain_C")},
    "total_successes": {"A": totA, "B": totB, "C": totC},
    "headline_27of28": {"A": True, "B": False, "C": False},
    "headline_204strict_plus44_4": {"A": 44.4, "B": -19.1, "C": -6.1},
    "headline_202strict_plus41_9": {"A": 41.9, "B": -13.6, "C": 3.9},
    "multi_property_affected": {
        "heavily": ["202 loose", "202 strict", "204 loose", "204 strict"],
        "mildly": ["102 loose", "102 strict"],
        "essentially_unchanged": ["101", "103", "104", "105", "106", "107", "108",
                                  "201", "203", "205", "206"],
    },
}
out["per_molecule_affected"] = {k: r["per_molecule"][k] for k in
                                ["102_loose", "102_strict", "202_loose", "202_strict",
                                 "204_loose", "204_strict"]}

with open("/home/lyw/ellm_mom_20261106/p0_reanalysis_final.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
print("rows", len(rows), "ge_baseline A/B/C", nA, nB, nC, "totals", totA, totB, totC)
print("below A:", out["derived"]["below_baseline"]["A"])
print("below B:", out["derived"]["below_baseline"]["B"])
print("below C:", out["derived"]["below_baseline"]["C"])
print("top5 B:", out["derived"]["top5_gains"]["B"])
print("top5 C:", out["derived"]["top5_gains"]["C"])
