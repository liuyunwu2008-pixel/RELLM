"""P0-4 (review yj.md items 2, 9): fixed-candidate-pool offline replay of the
four acceptance strategies A/B/C/D + real-arm comparison + paired tests.

Candidate pool per molecule per round, reconstructed zero-LLM from arm-D (main)
run logs and JSON records:

  edits : rule-edit candidates (log tags 【rulbank】 round-0 single /
          【rulebank_multi】 round-0 multi / 【rulebank】 round>=1), success=True
          new_smiles in order
  chat  : ChatMol candidates were not logged; the accepted molecule is re-inserted
          (flagged) when it is neither an edit candidate nor the XR
  xr    : JSON retrieval_conversation[round]['retrieval_drug'] (retrieved at end
          of round-1, appended to pool of round)

XR pool semantics (evidence: all 333 real XR-fallback successes across 103/202/
203/204 occurred in rounds with zero edit candidates):
  xr_mode='cond' : XR appended only when the edit list is empty (mirrors the
                   historical runs used as main data)
  xr_mode='full' : XR always appended (current code semantics; upper bound)

Strategies (matching real arms):
  A: first candidate only, no XR            (real arm: armA, --fix_mol 0)
  B: sequential edit candidates, no XR      (real arm: noxr)
  C: first candidate only + XR fallback     (real arm: armC)
  D: sequential candidates + XR fallback    (real arm: main data)
"""
import json
import re
import argparse
import hashlib
from functools import lru_cache
from pathlib import Path

import numpy as np

from review_common import RUN, satisfies

OUT = Path("/home/lyw/ellm_mom_20261106/review_experiments")
TASKS = [101, 102, 103, 104, 105, 106, 107, 108,
         201, 202, 203, 204, 205, 206]
MODES = ["loose", "strict"]
CONVENTIONS = ["A", "B", "C"]
ARMS = ["armA", "noxr", "armC", "D"]
TAG_RE = re.compile(r"【(?:rulbank|rulebank|rulebank_multi)】(.+)")


def parse_edits_per_round(log_text, with_metadata=False):
    out = {}
    attempts = {}
    samples = re.split(r">>>>> Sample \d+:\s*(\S+)", log_text)
    for i in range(1, len(samples), 2):
        smi = samples[i].strip()
        body = samples[i + 1]
        rounds = {}
        parts = re.split(r"----- round_index:(\d+)", body)
        for j in range(1, len(parts), 2):
            ridx = int(parts[j])
            seg = parts[j + 1]
            edits = []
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
                    if item.get("success") and item.get("new_smiles"):
                        edits.append(item["new_smiles"])
            if edits:
                rounds[ridx] = edits
        # Never combine candidates from different attempts into a synthetic run.
        # Retain the last block for inspection; repeated blocks are excluded from
        # quantitative replay by per_molecule_pools because no attempt ID links
        # the concatenated log to the final checkpoint.
        attempts[smi] = attempts.get(smi, 0) + 1
        out[smi] = rounds
    return (out, attempts) if with_metadata else out


def record_rounds(rec):
    conv = rec.get("retrieval_conversation", [])
    rounds = {}
    for idx, c in enumerate(conv):
        if not isinstance(c, dict):
            continue
        r = c.get("result")
        if not isinstance(r, int) or r < 0:
            continue
        if r not in rounds:
            rounds[r] = {}
        if c.get("generated_drug"):
            rounds[r]["generated_drug"] = c["generated_drug"]
        if c.get("retrieval_drug"):
            rounds[r]["retrieval_drug"] = c["retrieval_drug"]
        if c.get("answer") == "True":
            rounds[r]["answer"] = True
    return rounds


def replay_molecule(task, mode, smi, edits_by_round, rrec, convention,
                    xr_mode="cond"):
    hits = {s: False for s in "ABCD"}
    n_empty = 0
    n_chatmol = 0
    accept_round = None
    accept_gd = None
    for r, v in rrec.items():
        if v.get("answer"):
            accept_round = r
            accept_gd = v.get("generated_drug")
    max_r = max(list(edits_by_round.keys()) + list(rrec.keys()) + [0])

    def sat(c):
        return bool(satisfies_cached(task, smi, c, mode, convention))

    for r in range(0, max_r + 1):
        edits = edits_by_round.get(r, [])
        xr = rrec.get(r - 1, {}).get("retrieval_drug") if r >= 1 else None
        if xr:
            xr = xr.rstrip()
        chat = None
        if r == accept_round and accept_gd:
            gd = accept_gd.rstrip()
            if gd not in [e.rstrip() for e in edits] and gd != xr:
                chat = gd
                n_chatmol += 1
        pool_no_xr = list(edits) + ([chat] if chat else [])
        if xr_mode == "cond":
            pool_full = pool_no_xr + ([xr] if xr and not edits else [])
        else:
            pool_full = pool_no_xr + ([xr] if xr else [])
        if not pool_full:
            n_empty += 1
        if pool_no_xr and sat(pool_no_xr[0]):
            hits["A"] = True
        for c in pool_no_xr:
            if sat(c):
                hits["B"] = True
                break
        if pool_full and sat(pool_full[0]):
            hits["C"] = True
        for c in pool_full:
            if sat(c):
                hits["D"] = True
                break
        if hits["D"]:
            break
    return hits, n_empty, n_chatmol


@lru_cache(maxsize=100000)
def satisfies_cached(task, smi, candidate, mode, convention):
    return satisfies(task, smi, candidate, mode, convention)


def source_path(task, mode, shard, suffix, tag=None):
    stem = f"task_{task}_{mode}" if tag in (None, "D") else f"task_{task}_{tag}_{mode}"
    hierarchical = RUN / f"shard{shard}" / "results" / f"{stem}.{suffix}"
    flat = RUN / f"{stem}_s{shard}.{suffix}"
    if hierarchical.exists() and flat.exists():
        raise ValueError(f"Ambiguous source layout for {stem}, shard {shard}")
    return hierarchical if hierarchical.exists() else flat


ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def parse_runlog_ind(runlog_path):
    """Parse the per-shard process log (task_<t>_shard<s>.run.log[.gz]) which uses
    the 'ind:N, SMILES' format and contains the full per-round selected-candidate
    JSON (superset of the results log). Returns ({smiles: [candidate_smiles, ...]},
    {smiles: attempt_count}) using only the LAST ind block per molecule (the run
    after the final checkpoint surgery). Used only to fill molecules whose
    results-log block is missing; molecules already resolved from the results log
    are never re-read from here.
    """
    path = Path(runlog_path)
    if not path.exists():
        return {}, {}
    if str(path).endswith(".gz"):
        import gzip
        text = gzip.open(path, "rt", encoding="utf-8", errors="replace").read()
    else:
        text = path.read_text(encoding="utf-8", errors="replace")
    text = ANSI_RE.sub("", text)
    blocks = {}
    for m in re.finditer(r"ind:\d+,\s*(\S+)《《《《《《《《《《(.*?)(?=ind:\d+,|当前进程 PID|\Z)", text, re.S):
        smi = m.group(1).strip()
        blocks.setdefault(smi, []).append(m.group(2))
    out, attempts = {}, {}
    for smi, bodies in blocks.items():
        attempts[smi] = len(bodies)
        body = bodies[-1]
        rounds = {}
        ridx = 0
        pos = 0
        while True:
            j = body.find('{"property"', pos)
            if j < 0:
                break
            depth = 0
            k = j
            while k < len(body):
                c = body[k]
                if c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                    if depth == 0:
                        break
                k += 1
            try:
                d = json.loads(body[j:k + 1])
                edits = [item["new_smiles"] for item in d.get("selected", [])
                         if item.get("success") and item.get("new_smiles")]
                if edits:
                    rounds[ridx] = edits
            except Exception:
                pass
            ridx += 1
            pos = k + 1
        out[smi] = rounds

    # format 2: bare '{"property": ..., "mol": "<smi>", "selected": [...]}'
    # JSON lines (older builds) carry the molecule in the JSON itself. Successive
    # JSONs are assigned to successive rounds (flat-round approximation); at most
    # the last three are kept (a single three-round attempt).
    full_jsons = []
    pos = 0
    while True:
        j = text.find('{"property"', pos)
        if j < 0:
            break
        depth = 0
        k = j
        while k < len(text):
            c = text[k]
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    break
            k += 1
        try:
            d = json.loads(text[j:k + 1])
            if d.get("mol"):
                full_jsons.append(d)
        except Exception:
            pass
        pos = k + 1
    by_mol = {}
    for d in full_jsons:
        by_mol.setdefault(d["mol"], []).append(
            [item["new_smiles"] for item in d.get("selected", [])
             if item.get("success") and item.get("new_smiles")])
    for smi, lists in by_mol.items():
        if smi in out:
            continue
        attempts[smi] = len(lists)
        lists = lists[-3:]
        rounds = {r: edits for r, edits in enumerate(lists) if edits}
        if rounds:
            out[smi] = rounds
    return out, attempts


def load_records_tagged(task, mode, tag=None, shards=(1, 2, 3, 4)):
    rec = {}
    for s in shards:
        p = source_path(task, mode, s, "json", tag)
        if not p.exists():
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        for k, v in d.items():
            if k in rec:
                raise ValueError(f"Duplicate input across record shards: {task}/{mode}/{tag}: {k}")
            rec[k] = v
    return rec


def mcnemar(a, b):
    if len(a) != len(b):
        raise ValueError("Paired outcome vectors must have equal length")
    n = len(a)
    b_p = c_p = 0
    for x, y in zip(a, b):
        if x and not y:
            b_p += 1
        elif not x and y:
            c_p += 1
    if b_p + c_p == 0:
        return {"b": b_p, "c": c_p, "stat": None, "p": None}
    stat = (abs(b_p - c_p) - 1) ** 2 / (b_p + c_p)
    from scipy import stats as sps
    p = 1 - sps.chi2.cdf(stat, 1)
    return {"b": b_p, "c": c_p, "stat": float(stat), "p": float(p)}


def bootstrap_ci(hits, n_boot=5000, seed=0):
    if not hits:
        return {"mean": None, "ci95": None, "n": 0}
    rng = np.random.default_rng(seed)
    arr = np.array(hits, dtype=float)
    n = len(arr)
    means = [arr[rng.integers(0, n, n)].mean() for _ in range(n_boot)]
    return {"mean": float(arr.mean()),
            "ci95": [float(np.percentile(means, 2.5)),
                     float(np.percentile(means, 97.5))]}


def per_molecule_pools(task, mode):
    """Reconstruct per-molecule edits + records for one setting."""
    per_mol = {}
    recs = load_records_tagged(task, mode)
    for s in (1, 2, 3, 4):
        p = source_path(task, mode, s, "log")
        if not p.exists():
            continue
        edits, attempts = parse_edits_per_round(
            p.read_text(encoding="utf-8", errors="replace"), with_metadata=True)
        for smi, candidates in edits.items():
            if smi not in recs:
                continue
            if smi in per_mol:
                raise ValueError(f"Input occurs in multiple log shards: {task}/{mode}: {smi}")
            per_mol[smi] = {"edits": candidates, "attempt_count": attempts[smi],
                            "log_source": str(p), "log_status": "single_attempt" if attempts[smi] == 1 else "multiple_attempts"}
    # Fill missing-log molecules from the per-shard process log (ind format).
    # The process log stores the full per-round selected-candidate JSON; only the
    # last ind block per molecule is used, and the attempt count is recorded.
    for s in (1, 2, 3, 4):
        rp = RUN / f"task_{task}_shard{s}.run.log"
        rpgz = RUN / f"task_{task}_shard{s}.run.log.gz"
        rpath = rpgz if rpgz.exists() else rp
        if not rpath.exists():
            continue
        ind_edits, ind_attempts = parse_runlog_ind(rpath)
        for smi, candidates in ind_edits.items():
            if smi not in recs:
                continue
            if smi in per_mol and per_mol[smi]["log_status"] != "missing_log":
                continue  # results-log entry wins
            per_mol[smi] = {"edits": candidates, "attempt_count": ind_attempts.get(smi, 1),
                            "log_source": str(rpath),
                            "log_status": "runlog_single" if ind_attempts.get(smi, 1) == 1 else "runlog_multiple"}
    for smi, rec in recs.items():
        entry = per_mol.setdefault(smi, {"edits": {}, "attempt_count": 0,
                                       "log_source": None, "log_status": "missing_log"})
        entry["rrec"] = record_rounds(rec)
        entry["replay_eligible"] = entry["log_status"] in ("single_attempt", "runlog_single")
    return per_mol, recs


def replay_setting(task, mode, xr_mode="cond", convention="A", pools=None):
    per_mol, recs = per_molecule_pools(task, mode) if pools is None else pools
    h = {s: [] for s in "ABCD"}
    n_empty = n_chat = 0
    for smi, v in per_mol.items():
        if not v["replay_eligible"]:
            continue
        hits, ne, nc = replay_molecule(task, mode, smi, v.get("edits", {}),
                                       v.get("rrec", {}), convention, xr_mode)
        n_empty += ne
        n_chat += nc
        for s in "ABCD":
            h[s].append(hits[s])
    real_d = [any(isinstance(c, dict) and c.get("answer") == "True"
                  for c in v.get("retrieval_conversation", []))
              for smi, v in recs.items() if per_mol[smi]["replay_eligible"]]
    n = len(real_d)
    excluded_multiple = sum(v["log_status"] in ("multiple_attempts", "runlog_multiple")
                            for v in per_mol.values())
    excluded_missing = sum(v["log_status"] == "missing_log" for v in per_mol.values())
    assert n + excluded_multiple + excluded_missing == len(recs), (
        f"{task}/{mode}: conservation violated: evaluable {n} + multiple {excluded_multiple}"
        f" + missing {excluded_missing} != recorded {len(recs)}")
    return {
        "n_recorded": len(recs), "n_evaluable": n,
        "excluded_multiple_attempts": excluded_multiple,
        "excluded_missing_log": excluded_missing,
        "scope": "Conditional diagnostic on reconstructed, single-attempt pools; not online causal effects",
        "replay": {s: {"hits": int(sum(h[s])), "rate": round(100 * np.mean(h[s]), 1) if n else None}
                   for s in "ABCD"},
        "empty_rounds": n_empty, "chatmol_reinserted": n_chat,
        "real_D": {"hits": int(sum(real_d)), "rate": round(100 * np.mean(real_d), 1) if n else None,
                   "n": len(real_d)},
    }


def real_arm_hits(task, mode, tag):
    recs = load_records_tagged(task, mode, tag)
    return [any(isinstance(c, dict) and c.get("answer") == "True"
                for c in v.get("retrieval_conversation", []))
            for v in recs.values()]


def paired_tests(task, mode, per_mol, xr_mode="cond", convention="A"):
    """McNemar between replay strategies on the same molecule set."""
    vec = {s: [] for s in "ABCD"}
    for smi, v in per_mol.items():
        if not v["replay_eligible"]:
            continue
        hits, _, _ = replay_molecule(task, mode, smi, v.get("edits", {}),
                                     v.get("rrec", {}), convention, xr_mode)
        for s in "ABCD":
            vec[s].append(hits[s])
    out = {}
    for pair in [("A", "D"), ("B", "D"), ("C", "D")]:
        out[f"{pair[0]}_vs_{pair[1]}"] = mcnemar(vec[pair[0]], vec[pair[1]])
    out["D_bootstrap"] = bootstrap_ci(vec["D"])
    return out


def main():
    global RUN, OUT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=RUN)
    parser.add_argument("--output-dir", type=Path, default=OUT)
    args = parser.parse_args()
    RUN, OUT = args.data_dir.resolve(), args.output_dir.resolve()
    if not RUN.is_dir():
        parser.error(f"Data directory does not exist: {RUN}")
    OUT.mkdir(parents=True, exist_ok=True)
    report = {"settings": {}, "real_arms": {}, "paired": {}, "provenance": {
        "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "evaluator_sha256": hashlib.sha256(Path(__file__).with_name("review_common.py").read_bytes()).hexdigest(),
        "data_dir": str(RUN), "candidate_lists_complete": False,
        "selection": "Exclude missing log and multiple-attempt inputs; do not merge attempts"}}
    records_for_audit = {}
    for t in TASKS:
        for mode in MODES:
            key = f"{t}_{mode}"
            print(f"=== {key} ===", flush=True)
            per_mol, recs = per_molecule_pools(t, mode)
            if not recs:
                raise ValueError(f"No checkpoint records for {key}")
            records_for_audit[key] = per_mol
            r = {}
            for xr_mode, convention in [("cond", "A"), ("cond", "B"), ("cond", "C"), ("full", "A")]:
                r[f"{xr_mode}_{convention}"] = replay_setting(t, mode, xr_mode, convention, (per_mol, recs))
            report["settings"][key] = r
            report["paired"][key] = paired_tests(t, mode, per_mol, "cond", "A")
            print("  replay cond/A:", r["cond_A"]["replay"],
                  "real_D:", r["cond_A"]["real_D"], flush=True)
    from rdkit import rdBase
    report["provenance"]["rdkit_version"] = rdBase.rdkitVersion
    report["provenance"]["input_files"] = [
        {"path": str(p.relative_to(RUN)), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
        for p in sorted(RUN.rglob("task_*")) if p.suffix in (".json", ".log")
        and re.match(r"task_\d+_(?:loose|strict)(?:_s\d+)?\.(?:json|log)$", p.name)]
    total = {"recorded": 0, "evaluable": 0, "excluded_multiple": 0, "excluded_missing": 0}
    for key in report["settings"]:
        s = report["settings"][key]["cond_A"]
        for f in ("n_recorded", "n_evaluable", "excluded_multiple_attempts", "excluded_missing_log"):
            total[{"n_recorded": "recorded", "n_evaluable": "evaluable",
                   "excluded_multiple_attempts": "excluded_multiple",
                   "excluded_missing_log": "excluded_missing"}[f]] += s[f]
    assert total["evaluable"] + total["excluded_multiple"] + total["excluded_missing"] == total["recorded"], (
        f"Matrix conservation violated: {total}")
    report["provenance"]["matrix_conservation"] = total
    (OUT / "replay_pool_provenance.json").write_text(json.dumps(records_for_audit, indent=1), encoding="utf-8")
    (OUT / "p04_replay_results.json").write_text(
        json.dumps(report, indent=1, default=str), encoding="utf-8")
    print("saved", OUT / "p04_replay_results.json")

    # real arms for 202/203/205 (independent real runs of the four arms)
    real = {}
    for t in (202, 203, 205):
        for mode in MODES:
            key = f"{t}_{mode}"
            for tag in ["armA", "noxr", "armC", "D_rep1"]:
                recs = load_records_tagged(t, mode, tag)
                if recs:
                    hits = []
                    for v in recs.values():
                        conv = v.get("retrieval_conversation", [])
                        ok = False
                        if isinstance(conv, list):
                            ok = any(isinstance(c, dict) and c.get("answer") == "True" for c in conv)
                        hits.append(ok)
                    real.setdefault(key, {})[tag] = {
                        "hits": int(sum(hits)),
                        "rate": round(100 * np.mean(hits), 1),
                        "n": len(hits)}
    (OUT / "p04_real_arms.json").write_text(
        json.dumps(real, indent=1), encoding="utf-8")
    print("saved", OUT / "p04_real_arms.json")


if __name__ == "__main__":
    main()
