"""P0b 收集分析：聚合 p0b（conditional fallback）与 p0fix（full fallback）各 8 格，
计算命中率、XR/LLM 贡献分解、首成功轮分布，输出 p0b_collect_results.json。"""
import json, glob, sys
from pathlib import Path

BASE = Path('/home/lyw/ellm_mom_20261106/ellm_run_shards')
TASKS = ['103', '105']
MODES = ['loose', 'strict']
TAGS = ['p0fix', 'p0b']

from rdkit import Chem
from rdkit.Chem import DataStructs, AllChem

def morgan_fp(smi):
    m = Chem.MolFromSmiles(str(smi))
    return AllChem.GetMorganFingerprint(m, 2) if m else None

def tanimoto(a, b):
    fa, fb = morgan_fp(a), morgan_fp(b)
    if fa is None or fb is None:
        return None
    return DataStructs.TanimotoSimilarity(fa, fb)

def is_xr_round(g, xrs_before):
    if not g:
        return False
    gs = str(g).strip()
    for xr in xrs_before:
        if xr and str(xr).strip() == gs:
            return True
        t = tanimoto(gs, str(xr))
        if t is not None and t > 0.98:
            return True
    return False

def analyze(tag):
    out = {}
    for task in TASKS:
        for mode in MODES:
            stats = {'total': 0, 'success': 0, 'xr_success': 0, 'llm_success': 0,
                     'round_dist': {}, 'missing': 0}
            for shard in range(1, 5):
                f = BASE / f'shard{shard}' / 'results' / f'task_{task}_{tag}_{mode}.json'
                if not f.exists():
                    print(f'MISSING {f}', file=sys.stderr)
                    stats['missing'] += 1
                    continue
                data = json.loads(Path(f).read_text(encoding='utf-8'))
                for smi, v in data.items():
                    if not isinstance(v, dict):
                        continue
                    conv = v.get('retrieval_conversation', [])
                    stats['total'] += 1
                    xrs_seen = []
                    first_round, success_gen = None, None
                    for x in conv:
                        if not isinstance(x, dict):
                            continue
                        if x.get('retrieval_drug'):
                            xrs_seen.append(str(x['retrieval_drug']).strip())
                        if str(x.get('answer')).strip().lower() == 'true':
                            first_round = x.get('result')
                            success_gen = x.get('generated_drug')
                            break
                    if first_round is not None:
                        stats['success'] += 1
                        r = str(first_round)
                        stats['round_dist'][r] = stats['round_dist'].get(r, 0) + 1
                        if is_xr_round(success_gen, xrs_seen):
                            stats['xr_success'] += 1
                        else:
                            stats['llm_success'] += 1
            out[f'{task}_{mode}'] = stats
    return out

res = {tag: analyze(tag) for tag in TAGS}

print('=== P0b vs P0 (p0fix) ===')
print(f"{'cell':<12}{'tag':<8}{'total':>6}{'succ':>6}{'rate':>8}  {'XR':>5}{'LLM':>5}  round_dist")
for tag in TAGS:
    for task in TASKS:
        for mode in MODES:
            s = res[tag][f'{task}_{mode}']
            rate = 100 * s['success'] / s['total'] if s['total'] else 0
            print(f"task{task} {mode:<6}{tag:<8}{s['total']:>6}{s['success']:>6}{rate:>7.1f}%  {s['xr_success']:>5}{s['llm_success']:>5}  {s['round_dist']}")

out_path = BASE / 'p0b_collect_results.json'
out_path.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')
print(f'\nwritten: {out_path}')
