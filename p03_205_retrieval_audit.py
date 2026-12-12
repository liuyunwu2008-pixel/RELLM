"""P0-3 (review yj.md item 3): per-molecule audit of the task-205 retrieval gap.

Question: retrieval-only hits 100% on task 205 strict, RELLM hits 15%.
We reconstruct, for every input molecule, zero-LLM:
  a) the retrieval-only hit (query = input, full-database scan by Tanimoto desc)
  b) the pre-query top-1 XR and whether the scaffold gate passed
  c) every in-loop XR (query = LLM-generated molecule from the record)
  d) the actual success channel of the pipeline run
and report why the pipeline missed molecules the retrieval baseline finds.
"""
import json
import re
from pathlib import Path

import numpy as np

from review_common import (RUN, load_db, load_inputs, load_records,
                           satisfies, split_log, tanimoto)

TASK = 205
MODES = ["loose", "strict"]
OUT = Path("/home/lyw/ellm_mom_20261106/review_experiments")
OUT.mkdir(exist_ok=True)


def fp(smi):
    from rdkit import Chem
    from rdkit.Chem import AllChem
    m = Chem.MolFromSmiles(smi)
    return AllChem.GetMorganFingerprint(m, 2) if m is not None else None


def build_db_matrix(db, task, mode, convention):
    """Full-db scan, query = input: rank + sim of first satisfying neighbor."""
    from rdkit import DataStructs
    inps = load_inputs(task)
    dbm = db["sequence"].tolist()
    dbfps = [fp(x) for x in dbm]
    res = {}
    for smi in inps:
        qi = fp(smi)
        if qi is None:
            res[smi] = None
            continue
        sims = np.array(DataStructs.BulkTanimotoSimilarity(qi, dbfps))
        order = np.argsort(-sims)
        hit = None
        for rank, idx in enumerate(order):
            x = dbm[idx]
            if satisfies(task, smi, x, mode, convention):
                hit = {"smiles": x, "sim": float(sims[idx]), "rank": int(rank)}
                break
        res[smi] = hit
    return res


def parse_pipeline_log(task, mode):
    """Extract per-molecule: pre-query XR, per-round XRs, early-stop flag."""
    out = {}
    for s in (1, 2, 3, 4):
        p = RUN / f"shard{s}" / "results" / f"task_{task}_{mode}.log"
        if not p.exists():
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        samples = re.split(r">>>>> Sample \d+:\s*(\S+)", text)
        for i in range(1, len(samples), 2):
            smi = samples[i].strip()
            body = samples[i + 1]
            info = {"prequery": None, "prequery_early_stop": False,
                    "round_xrs": {}}
            m = re.search(r"DB预查询Top-1:\s*(\S+)\s*相似度=([\d.]+)", body)
            if m:
                info["prequery"] = {"smiles": m.group(1), "sim": float(m.group(2))}
            if re.search(r"Task early stopped", body):
                info["prequery_early_stop"] = True
            parts = re.split(r"----- round_index:(\d+)", body)
            for j in range(1, len(parts), 2):
                ridx = int(parts[j])
                seg = parts[j + 1]
                m = re.search(r"\[(?:loose|strict)\] ReDF找到XR:\s*(\S+),\s*相似度=([\d.]+)", seg)
                if not m:
                    m = re.search(r"\[(?:loose|strict)\] ReDF retrieved\s+(\S+?)\s*\(sim=([\d.]+)\)", seg)
                if m:
                    info["round_xrs"][ridx] = {"smiles": m.group(1), "sim": float(m.group(2))}
                elif re.search(r"ReDF无有效结果|ReDF 跳过", seg):
                    info["round_xrs"][ridx] = None
            out[smi] = info
    return out


def success_channel(task, mode):
    recs = load_records(task, mode)
    ch = {}
    for smi, rec in recs.items():
        conv = rec.get("retrieval_conversation", [])
        accepted = None
        for c in conv:
            if isinstance(c, dict) and c.get("answer") == "True":
                accepted = c
                break
        if accepted is None:
            ch[smi] = {"success": False}
            continue
        r = accepted.get("result")
        gd = accepted.get("generated_drug")
        rd = accepted.get("retrieval_drug")
        if r == 0:
            chan = "prequery"  # early stop writes to round 0
        elif rd and gd and rd == gd:
            chan = "xr_fallback"
        else:
            chan = "llm_edit"
        ch[smi] = {"success": True, "channel": chan, "accepted": gd,
                   "round": r, "xr": rd}
    return ch


report = {}
for mode in MODES:
    print(f"=== task 205 {mode} ===", flush=True)
    db = load_db(TASK)
    ro_c = build_db_matrix(db, TASK, mode, "C")  # retrieval-only convention
    ro_a = build_db_matrix(db, TASK, mode, "A")  # pipeline convention
    plog = parse_pipeline_log(TASK, mode)
    chan = success_channel(TASK, mode)

    per_mol = {}
    n_ro = n_pipe = 0
    for smi in load_inputs(TASK):
        ro = ro_c[smi]
        if ro:
            n_ro += 1
        c = chan.get(smi, {"success": False})
        if c["success"]:
            n_pipe += 1
        pg = plog.get(smi, {})
        xrs = pg.get("round_xrs", {})
        xr_list = [v for v in xrs.values() if v]
        # per-round XR satisfaction under pipeline convention A
        xr_sat_A = []
        xr_same_as_ro = []
        for x in xr_list:
            xr_sat_A.append(satisfies(TASK, smi, x["smiles"], mode, "A"))
            xr_same_as_ro.append(bool(ro) and ro["smiles"] == x["smiles"])
        pg_sat = None
        if pg.get("prequery"):
            pg_sat = satisfies(TASK, smi, pg["prequery"]["smiles"], mode, "A")
        per_mol[smi] = {
            "success": c["success"], "channel": c.get("channel"),
            "ro_hit": ro, "ro_a_hit": ro_a[smi],
            "prequery": pg.get("prequery"), "prequery_sat_A": pg_sat,
            "prequery_early_stop": pg.get("prequery_early_stop", False),
            "round_xrs": xr_list, "xr_sat_A": xr_sat_A,
            "xr_same_as_ro": xr_same_as_ro,
        }
    # summary
    fails = {k: v for k, v in per_mol.items() if not v["success"]}
    n_xr_any = sum(1 for v in fails.values() if v["round_xrs"])
    n_xr_sat = sum(1 for v in fails.values()
                   if any(v["xr_sat_A"]))
    n_pg_sat = sum(1 for v in fails.values() if v["prequery_sat_A"])
    n_pg_sat_diff_scaf = 0
    from review_common import UP
    import sys
    sys.path.insert(0, str(UP))
    from utils.lc_tool import is_same_scaffold
    for k, v in fails.items():
        if v["prequery_sat_A"] and v["prequery"] and not is_same_scaffold(k, v["prequery"]["smiles"]):
            n_pg_sat_diff_scaf += 1
    # stats of retrieval-only rank/sim among pipeline failures
    ro_ranks = [v["ro_hit"]["rank"] for v in fails.values() if v["ro_hit"]]
    ro_sims = [v["ro_hit"]["sim"] for v in fails.values() if v["ro_hit"]]
    xr_sims = [x["sim"] for v in fails.values() for x in v["round_xrs"]]
    report[mode] = {
        "n": len(per_mol), "n_ro_hit": n_ro, "n_pipe": n_pipe,
        "n_fail": len(fails),
        "fail_with_xr": n_xr_any,
        "fail_with_satisfying_xr_A": n_xr_sat,
        "fail_with_satisfying_prequery_A": n_pg_sat,
        "fail_prequery_sat_but_scaffold_diff": n_pg_sat_diff_scaf,
        "ro_rank_median": float(np.median(ro_ranks)) if ro_ranks else None,
        "ro_rank_max": int(max(ro_ranks)) if ro_ranks else None,
        "ro_sim_median": float(np.median(ro_sims)) if ro_sims else None,
        "xr_sim_median_vs_query": float(np.median(xr_sims)) if xr_sims else None,
    }
    print(json.dumps(report[mode], indent=1), flush=True)
    (OUT / f"p03_205_{mode}_permol.json").write_text(
        json.dumps(per_mol, indent=1), encoding="utf-8")

(OUT / "p03_205_summary.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
print("saved", OUT / "p03_205_summary.json")
