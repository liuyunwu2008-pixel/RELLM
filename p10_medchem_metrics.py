"""P1 (review yj.md items 6, 10): medchem plausibility evaluation of the
accepted outputs across all 28 settings, zero-LLM.

Metrics: SA score, QED, PAINS alerts, Brenk alerts, Lipinski violations,
MW, logP, TPSA, HBA/HBD, ring count. Compared input vs accepted output.
"""
import json
import sys
from pathlib import Path

import numpy as np
from rdkit import Chem
from rdkit.Chem import QED, Descriptors, rdMolDescriptors
from rdkit.Chem import RDConfig
sys.path.append(RDConfig.RDContribDir)
from SA_Score import sascorer

from review_common import RUN, load_records

OUT = Path("/home/lyw/ellm_mom_20261106/review_experiments")
TASKS = [101, 102, 103, 104, 105, 106, 107, 108,
         201, 202, 203, 204, 205, 206]
MODES = ["loose", "strict"]

from rdkit.Chem import FilterCatalog
_pains = None
_brenk = None


def get_filters():
    global _pains, _brenk
    if _pains is None:
        params = FilterCatalog.FilterCatalogParams()
        params.AddCatalog(FilterCatalog.FilterCatalogParams.FilterCatalogs.PAINS)
        _pains = FilterCatalog.FilterCatalog(params)
        params2 = FilterCatalog.FilterCatalogParams()
        params2.AddCatalog(FilterCatalog.FilterCatalogParams.FilterCatalogs.BRENK)
        _brenk = FilterCatalog.FilterCatalog(params2)
    return _pains, _brenk


def metrics(smiles):
    m = Chem.MolFromSmiles(smiles)
    if m is None:
        return None
    pains, brenk = get_filters()
    entry_p = pains.GetFirstMatch(m)
    entry_b = brenk.GetFirstMatch(m)
    mw = Descriptors.MolWt(m)
    logp = Descriptors.MolLogP(m)
    tpsa = rdMolDescriptors.CalcTPSA(m)
    hba = rdMolDescriptors.CalcNumHBA(m)
    hbd = rdMolDescriptors.CalcNumHBD(m)
    n_lip = sum([mw > 500, logp > 5, hba > 10, hbd > 5])
    return {
        "sa": round(sascorer.calculateScore(m), 3),
        "qed": round(QED.qed(m), 3),
        "pains": bool(entry_p is not None),
        "pains_name": entry_p.GetDescription() if entry_p else None,
        "brenk": bool(entry_b is not None),
        "brenk_name": entry_b.GetDescription() if entry_b else None,
        "mw": round(mw, 1),
        "logp": round(logp, 2),
        "tpsa": round(tpsa, 1),
        "hba": hba, "hbd": hbd,
        "lipinski_violations": n_lip,
        "n_rings": rdMolDescriptors.CalcNumRings(m),
        "n_rotb": rdMolDescriptors.CalcNumRotatableBonds(m),
    }


def agg(list_of_metrics, key):
    vals = [m[key] for m in list_of_metrics if m is not None]
    if not vals:
        return None
    if isinstance(vals[0], bool):
        return {"rate": round(100 * np.mean(vals), 1), "n": len(vals)}
    return {"mean": round(float(np.mean(vals)), 3),
            "median": round(float(np.median(vals)), 3),
            "n": len(vals)}


report = {}
for t in TASKS:
    for mode in MODES:
        recs = load_records(t, mode)
        in_met = []
        out_met = []
        out_met_succ = []
        for smi, rec in recs.items():
            mi = metrics(smi)
            if mi:
                in_met.append(mi)
            for c in rec.get("retrieval_conversation", []):
                if isinstance(c, dict) and c.get("answer") == "True":
                    gd = c.get("generated_drug")
                    if gd:
                        mo = metrics(gd.rstrip())
                        if mo:
                            out_met.append(mo)
                    break
        report[f"{t}_{mode}"] = {
            "n_molecules": len(recs),
            "n_accepted": len(out_met),
            "input": {k: agg(in_met, k) for k in
                      ["sa", "qed", "pains", "brenk", "mw", "logp", "tpsa",
                       "lipinski_violations", "n_rings", "n_rotb"]},
            "accepted": {k: agg(out_met, k) for k in
                         ["sa", "qed", "pains", "brenk", "mw", "logp", "tpsa",
                          "lipinski_violations", "n_rings", "n_rotb"]},
        }

(OUT / "p10_medchem_metrics.json").write_text(
    json.dumps(report, indent=1), encoding="utf-8")
print("saved", OUT / "p10_medchem_metrics.json")
for k in ["101_strict", "103_strict", "202_strict", "205_strict"]:
    r = report[k]
    print(k, "| input SA mean:", r["input"]["sa"]["mean"],
          "| accepted SA mean:", r["accepted"]["sa"]["mean"],
          "| accepted PAINS%:", r["accepted"]["pains"]["rate"],
          "| accepted Brenk%:", r["accepted"]["brenk"]["rate"])
