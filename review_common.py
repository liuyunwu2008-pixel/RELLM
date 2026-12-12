"""RELLM review experiments: shared utilities (zero-LLM offline analysis).

Evaluation conventions (see Table S5 of the manuscript):
  A: input Kekulized, candidate aromatic (upstream evaluator convention)
  B: both Kekulized
  C: both aromatic
"""
import json
import os
import re
from pathlib import Path

import numpy as np
import pandas as pd
from rdkit import Chem
from rdkit.Chem import AllChem, DataStructs, Descriptors, QED, rdMolDescriptors

UP = Path("/home/lyw/ellm_mom_20261106/upstream/ELLM-MOM")
RUN = Path("/home/lyw/ellm_mom_20261106/ellm_run_shards")
DBFILE = UP / "data/small_molecule/250k_rndm_zinc_drugs_clean_3.csv"

THRESH = {101: (0, 0.5), 102: (0, 0.5), 103: (0, 0.1), 104: (0, 0.1),
          105: (0, 10), 106: (0, 10), 107: (0, 1), 108: (0, 1)}
MULTI = {201: (101, 107), 202: (102, 107), 203: (101, 108),
         204: (102, 108), 205: (101, 105), 206: (101, 106)}
PROP_COL = {101: 0, 102: 0, 103: 1, 104: 1, 105: 2, 106: 2, 107: 3, 108: 4}
DECREASE = {101, 104, 105}


def prop_vec(mol, kekulize=False):
    m = Chem.MolFromSmiles(mol) if isinstance(mol, str) else Chem.Mol(mol)
    if m is None:
        return None
    if kekulize:
        try:
            Chem.Kekulize(m)
        except Exception:
            pass
    return np.array([Descriptors.MolLogP(m), QED.qed(m),
                     rdMolDescriptors.CalcTPSA(m),
                     rdMolDescriptors.CalcNumHBA(m),
                     rdMolDescriptors.CalcNumHBD(m)])


def check_single(task, p_in, p_out, mode):
    col = PROP_COL[task]
    th = THRESH[task][0 if mode == "loose" else 1]
    if task in DECREASE:
        return p_out[col] < p_in[col] - th
    return p_out[col] > p_in[col] + th


def satisfies(task, in_smiles, out_smiles, mode, convention="A"):
    """Convention A: input Kekulized, output aromatic (upstream default).
    B: both Kekulized.  C: both aromatic."""
    mi = Chem.MolFromSmiles(in_smiles)
    mo = Chem.MolFromSmiles(out_smiles)
    if mi is None or mo is None:
        return False
    kek_in = convention in ("A", "B")
    kek_out = convention == "B"
    pi = prop_vec(mi, kek_in)
    po = prop_vec(mo, kek_out)
    if pi is None or po is None:
        return False
    if task in MULTI:
        return all(check_single(t, pi, po, mode) for t in MULTI[task])
    return check_single(task, pi, po, mode)


def tanimoto(s1, s2):
    m1, m2 = Chem.MolFromSmiles(s1), Chem.MolFromSmiles(s2)
    if m1 is None or m2 is None:
        return 0.0
    return DataStructs.TanimotoSimilarity(
        AllChem.GetMorganFingerprint(m1, 2),
        AllChem.GetMorganFingerprint(m2, 2))


def load_inputs(task):
    smis = set()
    for s in range(1, 5):
        for f in sorted((RUN / f"shard{s}").glob("results/task_%s_*.json" % task)):
            if any(t in f.name for t in ("rep1", "armA", "noxr", "armC", "vorb")):
                continue
            if "loose" not in f.name and "strict" not in f.name:
                continue
            smis.update(json.loads(f.read_text(encoding="utf-8")).keys())
            break
    return sorted(smis)


def load_db(task, seed=0):
    inputs = load_inputs(task)
    df = pd.read_csv(DBFILE)[["smiles"]].rename(columns={"smiles": "sequence"})
    for smi in inputs:
        df = df[df["sequence"].str.find(smi) < 0]
    return df.sample(10000, random_state=seed).reset_index(drop=True)


def load_records(task, mode, shards=(1, 2, 3, 4)):
    """Merge per-molecule JSON records across shards."""
    rec = {}
    for s in shards:
        p = RUN / f"shard{s}" / "results" / f"task_{task}_{mode}.json"
        if not p.exists():
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        for k, v in d.items():
            if k not in rec:
                rec[k] = v
    return rec


def split_log(path_text):
    """Split a concatenated results log into per-sample segments.

    Returns dict: input_smiles -> list of round blocks (round_index, text).
    """
    out = {}
    samples = re.split(r">>>>> Sample \d+:\s*(\S+)", path_text)
    for i in range(1, len(samples), 2):
        smi = samples[i].strip()
        body = samples[i + 1]
        rounds = {}
        parts = re.split(r"----- round_index:(\d+)", body)
        for j in range(1, len(parts), 2):
            rounds[int(parts[j])] = parts[j + 1]
        out[smi] = rounds
    return out
