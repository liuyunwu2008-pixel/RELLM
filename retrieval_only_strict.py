"""严格 retrieval-only 基线：对每个输入分子直接搜库（无 LLM、无生成、无轮次）。
口径与管线 ReDF 一致：seed 0 抽样的 1 万 DB、Morgan r=2 count 指纹 Tanimoto 降序、
第一个满足 loose/strict 约束的邻居记为命中。零 LLM 成本。
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from rdkit import Chem
from rdkit.Chem import QED, Descriptors, rdMolDescriptors, AllChem, DataStructs

UP = Path("/home/lyw/ellm_mom_20261106/upstream/ELLM-MOM")
RUN = Path("/home/lyw/ellm_mom_20261106/ellm_run_shards")
DBFILE = UP / "data/small_molecule/250k_rndm_zinc_drugs_clean_3.csv"

TASKS = ['101', '102', '103', '104', '105', '106', '107', '108',
         '201', '202', '203', '204', '205', '206']
MODES = ['loose', 'strict']
THRESH = {101: (0, 0.5), 102: (0, 0.5), 103: (0, 0.1), 104: (0, 0.1),
          105: (0, 10), 106: (0, 10), 107: (0, 1), 108: (0, 1)}
MULTI = {201: (101, 107), 202: (102, 107), 203: (101, 108),
         204: (102, 108), 205: (101, 105), 206: (101, 106)}
# 属性列: 0 logp, 1 qed, 2 tpsa, 3 hba, 4 hbd
PROP_COL = {101: 0, 102: 0, 103: 1, 104: 1, 105: 2, 106: 2, 107: 3, 108: 4}
DECREASE = {101, 104, 105}


def load_inputs(task):
    smis = set()
    for s in range(1, 5):
        for shard_file in sorted((RUN / f"shard{s}").glob(f"results/task_{task}_*.json")):
            name = shard_file.name
            if "rep1" in name or "armA" in name or "noxr" in name or "armC" in name:
                continue
            if "loose" not in name and "strict" not in name:
                continue
            d = json.loads(shard_file.read_text(encoding="utf-8"))
            smis.update(d.keys())
            break  # 每个分片一个 mode 文件即可拿到该分片全部输入
    return sorted(smis)


def load_db(input_smis, seed=0):
    df = pd.read_csv(DBFILE)[['smiles']].rename(columns={"smiles": "sequence"})
    for s in input_smis:
        df = df[df['sequence'].str.find(s) < 0]
    df = df.sample(10000, random_state=seed).reset_index(drop=True)
    return df['sequence'].tolist()


def prop_vec(mol):
    return np.array([Descriptors.MolLogP(mol), QED.qed(mol),
                     rdMolDescriptors.CalcTPSA(mol),
                     rdMolDescriptors.CalcNumHBA(mol),
                     rdMolDescriptors.CalcNumHBD(mol)])


def satisfies_mask(task, P_sorted, p_in, mode):
    """P_sorted: (n,5) 按相似度降序的 DB 性质矩阵；返回 (n,) bool 掩码。"""
    t = int(task)
    if t in MULTI:
        mask = np.ones(len(P_sorted), dtype=bool)
        for sub in MULTI[t]:
            mask &= single_mask(sub, P_sorted, p_in, mode)
        return mask
    return single_mask(t, P_sorted, p_in, mode)


def single_mask(t2, P_sorted, p_in, mode):
    col = PROP_COL[t2]
    th = THRESH[t2][0 if mode == 'loose' else 1]
    col_in = p_in[col]
    col_db = P_sorted[:, col]
    if t2 in DECREASE:
        return col_db < col_in - th
    return col_db > col_in + th


results = {}
for t in TASKS:
    inputs = load_inputs(t)
    db_smis = load_db(inputs)
    # DB 指纹 + 性质预计算（无效分子置 NaN 性质，指纹为 None）
    fp_db, P_db_rows = [], []
    for s in db_smis:
        m = Chem.MolFromSmiles(s)
        if m is None:
            fp_db.append(None)
            P_db_rows.append(np.full(5, np.nan))
        else:
            fp_db.append(AllChem.GetMorganFingerprint(m, 2))
            P_db_rows.append(prop_vec(m))
    P_db = np.vstack(P_db_rows)
    for mode in MODES:
        n_hit, ranks, sims_hit = 0, [], []
        for q in inputs:
            mq = Chem.MolFromSmiles(q)
            if mq is None:
                continue
            fp_q = AllChem.GetMorganFingerprint(mq, 2)
            sims = np.array([DataStructs.TanimotoSimilarity(fp_q, f) if f is not None else 0.0
                             for f in fp_db])
            order = np.argsort(-sims, kind='stable')
            p_in = prop_vec(mq)
            mask = satisfies_mask(t, P_db[order], p_in, mode)
            idx = int(np.argmax(mask))
            if mask[idx]:
                n_hit += 1
                ranks.append(idx + 1)
                sims_hit.append(float(sims[order[idx]]))
        results[f'{t}_{mode}'] = {
            'total': len(inputs), 'hits': n_hit,
            'hit_rate': round(n_hit / len(inputs) * 100, 1) if inputs else 0,
            'median_rank': float(np.median(ranks)) if ranks else None,
            'median_sim': round(float(np.median(sims_hit)), 3) if sims_hit else None,
        }
        print(f"{t}-{mode[0]}: {results[f'{t}_{mode}']['hit_rate']}%  "
              f"(median rank {results[f'{t}_{mode}']['median_rank']}, "
              f"sim {results[f'{t}_{mode}']['median_sim']})", flush=True)

out = Path("/tmp/retrieval_only_strict.json")
out.write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
print('saved', out)
