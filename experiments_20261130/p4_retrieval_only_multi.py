"""P4 multi-attribute retrieval-only (2026-12-01): 202/204 x loose/strict, zero-token.
202 = logP up + HBA up; 204 = logP up + HBD up. Same retrieval spec as pipeline
ReDF: 10k DB sampled seed 0, Morgan r=2 count fps, Tanimoto descending, first
neighbor satisfying the joint constraint counts as hit."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from rdkit import Chem
from rdkit.Chem import QED, Descriptors, rdMolDescriptors, AllChem, DataStructs

UP = Path("/home/lyw/ellm_mom_20261106/upstream/ELLM-MOM")
RUN = Path("/home/lyw/ellm_mom_20261106/ellm_run_shards")
DBFILE = UP / "data/small_molecule/250k_rndm_zinc_drugs_clean_3.csv"
# task -> (sub-task prop cols, loose thresholds, strict thresholds)
# col: 0 logp, 1 qed, 2 tpsa, 3 hba, 4 hbd
SPEC = {
    '202': ([(0, 'up', 0.0, 0.5), (3, 'up', 0.0, 1.0)]),  # logP up, HBA up
    '204': ([(0, 'up', 0.0, 0.5), (4, 'up', 0.0, 1.0)]),  # logP up, HBD up
}

def load_inputs(task):
    smis = set()
    for s in range(1, 5):
        f = RUN / f"shard{s}" / "results" / f"task_{task}_loose.json"
        if not f.exists():
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        smis.update(d.keys())
    return sorted(smis)

def prop_vec(mol):
    return np.array([Descriptors.MolLogP(mol), QED.qed(mol),
                     rdMolDescriptors.CalcTPSA(mol),
                     rdMolDescriptors.CalcNumHBA(mol),
                     rdMolDescriptors.CalcNumHBD(mol)])

results = {}
for t in ['202', '204']:
    inputs = load_inputs(t)
    df = pd.read_csv(DBFILE)[['smiles']].rename(columns={"smiles": "sequence"})
    for s in inputs:
        df = df[df['sequence'].str.find(s) < 0]
    db_smis = df.sample(10000, random_state=0)['sequence'].tolist()
    fp_db, P_db_rows = [], []
    for s in db_smis:
        m = Chem.MolFromSmiles(s)
        if m is None:
            fp_db.append(None); P_db_rows.append(np.full(5, np.nan))
        else:
            fp_db.append(AllChem.GetMorganFingerprint(m, 2)); P_db_rows.append(prop_vec(m))
    P_db = np.vstack(P_db_rows)
    subs = SPEC[t]
    for mode in MODES := ['loose', 'strict']:
        ti = 2 if mode == 'strict' else 0
        n_hit, ranks, sims_hit = 0, [], []
        for q in inputs:
            mq = Chem.MolFromSmiles(q)
            if mq is None:
                continue
            fp_q = AllChem.GetMorganFingerprint(mq, 2)
            sims = [DataStructs.TanimotoSimilarity(fp_q, fp) if fp is not None else -1.0 for fp in fp_db]
            order = np.argsort(sims)[::-1]
            p_in = prop_vec(mq)
            hit = False
            for rank, idx in enumerate(order):
                if sims[idx] <= 0:
                    break
                ok = True
                for col, direc, th_loose, th_strict in subs:
                    th = th_strict if mode == 'strict' else th_loose
                    if np.isnan(P_db[idx, col]):
                        ok = False; break
                    if direc == 'up':
                        if not (P_db[idx, col] > p_in[col] + th):
                            ok = False; break
                    else:
                        if not (P_db[idx, col] < p_in[col] - th):
                            ok = False; break
                if ok:
                    hit = True; ranks.append(rank); sims_hit.append(sims[idx]); break
            if hit:
                n_hit += 1
        results[f'{t}_{mode}'] = {'total': len(inputs), 'hit': n_hit,
                                   'rate': 100 * n_hit / len(inputs),
                                   'median_rank': float(np.median(ranks)) if ranks else None,
                                   'median_sim': float(np.median(sims_hit)) if sims_hit else None}
        print(f'task{t} {mode}: {n_hit}/{len(inputs)} = {100*n_hit/len(inputs):.1f}%  '
              f'median_rank={results[f"{t}_{mode}"]["median_rank"]}  median_sim={results[f"{t}_{mode}"]["median_sim"]}')

out = RUN / 'p4_retrieval_only_multi.json'
out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding='utf-8')
print('written:', out)
