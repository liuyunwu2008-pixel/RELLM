"""retrieval-only 基线：无 LLM 的纯检索+性质过滤命中率。
对每个分子，取 ReDF 检索参考分子（XR，检索库中与输入最相似且满足约束的分子），
直接评估 XR 是否满足任务约束——即"不用 LLM 优化，直接从库中取近邻"的命中率。
零 LLM 成本，数据全部来自现有结果 JSON 的 retrieval_drug 记录。
"""
import json, sys, glob
from pathlib import Path

BASE = Path("/home/lyw/ellm_mom_20261106/ellm_run_shards")
TASKS = ['101','102','103','104','105','106','107','108','201','202','203','204','205','206']
MODES = ['loose','strict']

from rdkit import Chem
from rdkit.Chem import QED, Descriptors, rdMolDescriptors, DataStructs, AllChem

THRESH = {
    101: {"loose": 0, "strict": 0.5}, 102: {"loose": 0, "strict": 0.5},
    103: {"loose": 0, "strict": 0.1}, 104: {"loose": 0, "strict": 0.1},
    105: {"loose": 0, "strict": 10}, 106: {"loose": 0, "strict": 10},
    107: {"loose": 0, "strict": 1}, 108: {"loose": 0, "strict": 1},
}
MULTI = {
    201: (101, 107), 202: (102, 107), 203: (101, 108),
    204: (102, 108), 205: (101, 105), 206: (101, 106),
}

def prop_val(task_id, mol):
    if task_id in (101, 102):
        return Descriptors.MolLogP(mol)
    if task_id in (103, 104):
        return QED.qed(mol)
    if task_id in (105, 106):
        return rdMolDescriptors.CalcTPSA(mol)
    if task_id == 107:
        return rdMolDescriptors.CalcNumHBA(mol)
    if task_id == 108:
        return rdMolDescriptors.CalcNumHBD(mol)
    raise ValueError(task_id)

def single_ok(task_id, v_in, v_out, mode):
    t = THRESH[task_id][mode]
    if task_id in (101, 104, 105):
        return v_out < v_in - t
    return v_out > v_in + t

def mol_ok(task_id, s_in, s_out, mode):
    mi, mo = Chem.MolFromSmiles(s_in), Chem.MolFromSmiles(s_out)
    if mi is None or mo is None:
        return False
    Chem.Kekulize(mi)
    t = int(task_id)
    if t in MULTI:
        return all(single_ok(sub, prop_val(sub, mi), prop_val(sub, mo), mode)
                   for sub in MULTI[t])
    return single_ok(t, prop_val(t, mi), prop_val(t, mo), mode)

results = {}
for t in TASKS:
    for m in MODES:
        n_total = 0
        n_with_xr = 0
        n_xr_hit = 0
        for shard_file in sorted(glob.glob(str(BASE / 'shard*' / 'results' / f'task_{t}_{m}.json'))):
            data = json.loads(Path(shard_file).read_text(encoding='utf-8'))
            for smi, v in data.items():
                conv = v.get('retrieval_conversation', []) if isinstance(v, dict) else []
                n_total += 1
                # 收集该分子出现过的所有 XR（任一检索轮）
                xrs = []
                for x in conv:
                    if isinstance(x, dict) and x.get('retrieval_drug'):
                        xr = str(x['retrieval_drug']).strip()
                        if xr not in xrs:
                            xrs.append(xr)
                if not xrs:
                    continue
                n_with_xr += 1
                # retrieval-only 命中：存在一个检索到的 XR 满足约束
                if any(mol_ok(t, smi, xr, m) for xr in xrs):
                    n_xr_hit += 1
        results[f'{t}_{m}'] = {
            'total': n_total, 'with_xr': n_with_xr,
            'xr_hit': n_xr_hit,
            'hit_rate': round(n_xr_hit / n_total * 100, 1) if n_total else 0,
        }

print(f"{'setting':<10}{'total':>6}{'withXR':>8}{'XRhit':>7}{'rate%':>8}")
for t in TASKS:
    for m in MODES:
        r = results[f'{t}_{m}']
        print(f"{t}-{m[0]:<7}{r['total']:>6}{r['with_xr']:>8}{r['xr_hit']:>7}{r['hit_rate']:>8}")

Path('/tmp/retrieval_only.json').write_text(json.dumps(results, indent=1), encoding='utf-8')
print('saved /tmp/retrieval_only.json')
