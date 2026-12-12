"""Recompute saved endpoints; this is not a reconstruction of historical LLM runs.

Run from any directory. RDKit 2026.03.3 is required for the reported audit.
The acceptance helper specifies only a fixed-pool decision. It does not choose
the unsuccessful successor state or authenticate historical source revisions.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from rdkit import Chem, RDLogger, rdBase, DataStructs
from rdkit.Chem import Crippen, QED, rdMolDescriptors, rdFingerprintGenerator
from rdkit.Chem.Scaffolds import MurckoScaffold

ROOT = Path(__file__).resolve().parents[3]
TASKS = {
    101: [('logp', -1, .5)], 102: [('logp', 1, .5)],
    103: [('qed', 1, .1)], 104: [('qed', -1, .1)],
    105: [('tpsa', -1, 10)], 106: [('tpsa', 1, 10)],
    107: [('hba', 1, 1)], 108: [('hbd', 1, 1)],
    201: [('logp', -1, .5), ('hba', 1, 1)],
    202: [('logp', 1, .5), ('hba', 1, 1)],
    203: [('logp', -1, .5), ('hbd', 1, 1)],
    204: [('logp', 1, .5), ('hbd', 1, 1)],
    205: [('logp', -1, .5), ('tpsa', -1, 10)],
    206: [('logp', -1, .5), ('tpsa', 1, 10)],
}

def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def load(path):
    def unique(pairs):
        d = {}
        for k, v in pairs:
            if k in d:
                raise ValueError(f'duplicate JSON key {k!r}')
            d[k] = v
        return d
    return json.loads(Path(path).read_text(encoding='utf-8-sig'), object_pairs_hook=unique)

def props(smiles, kekulize=False):
    mol = Chem.MolFromSmiles(smiles) if isinstance(smiles, str) else None
    if mol is None or mol.GetNumAtoms() == 0:
        raise ValueError('invalid or absent SMILES')
    if kekulize:
        Chem.Kekulize(mol, clearAromaticFlags=False)
    return {'logp': Crippen.MolLogP(mol), 'qed': QED.qed(mol),
            'tpsa': rdMolDescriptors.CalcTPSA(mol),
            'hba': rdMolDescriptors.CalcNumHBA(mol),
            'hbd': rdMolDescriptors.CalcNumHBD(mol)}

def evaluate(input_smiles, output_smiles, task, mode, convention):
    if task not in TASKS or mode not in ('loose', 'strict') or convention not in ('A','B','C'):
        raise ValueError('invalid task, mode or evaluator convention')
    a = props(input_smiles, convention in ('A','B'))
    b = props(output_smiles, convention == 'B')
    deltas = {p: b[p]-a[p] for p, _, _ in TASKS[task]}
    ok = all(sign*deltas[p] > (threshold if mode == 'strict' else 0)
             for p, sign, threshold in TASKS[task])
    return ok, deltas

def accept_candidates(input_smiles, edits, reference, task, mode, convention,
                      evaluation='sequential', fallback='full', round_number=1):
    if task not in TASKS or mode not in ('loose', 'strict') or convention not in ('A','B','C'):
        raise ValueError('invalid task, mode or evaluator convention')
    if evaluation not in ('first','sequential') or fallback not in ('off','conditional','full'):
        raise ValueError('invalid acceptance policy')
    if round_number < 1:
        raise ValueError('round_number must be positive')
    props(input_smiles)
    def valid_candidate(s):
        if not isinstance(s, str) or not s.strip():
            return False
        mol = Chem.MolFromSmiles(s)
        return mol is not None and mol.GetNumAtoms() > 0
    candidates = [(s, 'generated') for s in edits
                  if s != input_smiles and valid_candidate(s)]
    if round_number >= 2 and reference is not None and fallback != 'off':
        if fallback == 'full' or not candidates:
            if valid_candidate(reference):
                candidates.append((reference, 'retrieved-reference'))
    checked = candidates[:1] if evaluation == 'first' else candidates
    for i, (s, channel) in enumerate(checked, 1):
        if evaluate(input_smiles, s, task, mode, convention)[0]:
            return {'success': True, 'winner': s, 'channel': channel, 'evaluated': i}
    return {'success': False, 'winner': None, 'channel': None, 'evaluated': len(checked)}

def first_success(record):
    rounds = record.get('retrieval_conversation', [])
    if not isinstance(rounds, list):
        raise ValueError('unsupported conversation schema')
    for i, r in enumerate(rounds):
        if r.get('answer') is True or r.get('answer') == 'True':
            s = r.get('generated_drug')
            if not isinstance(s, str) or not s:
                raise ValueError('success without a saved output')
            return i, s
    return None, None

def run(output_dir):
    if rdBase.rdkitVersion != '2026.03.3':
        raise RuntimeError(f'Expected RDKit 2026.03.3, got {rdBase.rdkitVersion}')
    RDLogger.DisableLog('rdApp.warning')
    data = ROOT/'paper/v2/data'
    manifest = load(data/'revision_evidence_manifest.json')
    groups = []
    for setting, cell in manifest['main_matrix_cells'].items():
        groups.append(('main', setting, '', 'A', [ROOT/p for p in cell['sources']]))
    for task in (202,203,205):
        for mode in ('loose','strict'):
            for arm in ('armA_rep2','noxr_rep2','armC_rep2','D_rep2'):
                groups.append(('rep2',f'{task}_{mode}',arm,'A',sorted((data/'rep2_records').glob(f'task_{task}_{arm}_{mode}_shard*.json'))))
    for task in TASKS:
        for mode in ('loose','strict'):
            folder, tag = ('symC_records','symC') if task in (202,204) else ('symC_all_records','symC_all')
            groups.append(('symC',f'{task}_{mode}','','C',sorted((data/folder).glob(f'task_{task}_{tag}_{mode}_shard*.json'))))
    assert len(groups) == 80
    rows, cells, input_sets, source_hashes = [], {}, {}, {}
    fp = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048)
    main_unique = {}
    for family, setting, arm, conv, files in groups:
        if len(files) != 4:
            raise ValueError(f'{family}/{setting}/{arm} expected four shards, got {len(files)}')
        task, mode = setting.split('_'); task = int(task)
        ids, outputs, count, mismatch = set(), set(), 0, []
        for path in files:
            source_hashes[path.relative_to(ROOT).as_posix()] = sha(path)
            checkpoint = load(path)
            for inp, rec in checkpoint.items():
                if inp in ids:
                    raise ValueError(f'duplicate input in {family}/{setting}/{arm}')
                ids.add(inp)
                round_number, winner = first_success(rec)
                row = {'family':family, 'setting':setting, 'arm':arm, 'input':inp,
                       'source':path.relative_to(ROOT).as_posix(), 'saved_success':winner is not None,
                       'winner':winner or '', 'round':round_number, 'convention':conv}
                if winner is not None:
                    count += 1
                    ok, delta = evaluate(inp,winner,task,mode,conv)
                    row.update({'endpoint_pass':ok,'deltas':json.dumps(delta,sort_keys=True)})
                    if not ok: mismatch.append(inp)
                    mi, mo = Chem.MolFromSmiles(inp), Chem.MolFromSmiles(winner)
                    canon = Chem.MolToSmiles(mo, isomericSmiles=True);outputs.add(canon)
                    row['canonical_output'] = canon
                    if family == 'main':
                        refs = {r.get('retrieval_drug') for r in rec.get('retrieval_conversation',[]) if isinstance(r.get('retrieval_drug'),str)}
                        row['retrieval_string_match'] = winner in refs
                        row['morgan_tanimoto'] = DataStructs.TanimotoSimilarity(fp.GetFingerprint(mi), fp.GetFingerprint(mo))
                        si = Chem.MolToSmiles(MurckoScaffold.GetScaffoldForMol(mi),isomericSmiles=True)
                        so = Chem.MolToSmiles(MurckoScaffold.GetScaffoldForMol(mo),isomericSmiles=True)
                        row['exact_murcko_match'] = si == so
                        row['input_murcko_empty'] = not si
                        row['canonical_output'] = canon
                rows.append(row)
        key='/'.join((family,setting,arm)).rstrip('/')
        cells[key]={'n':len(ids),'success':count,'rate':count/len(ids)*100,
                    'accepted_endpoint_mismatches':len(mismatch),'mismatch_inputs':mismatch,'sources':[p.relative_to(ROOT).as_posix() for p in files]}
        input_sets[key]=ids
        assert len(ids)==200, key
        if family=='main':
            assert count == manifest['main_matrix_cells'][setting]['success'], key
            main_unique[setting]=len(outputs)
    for task in (202,203,205):
        for mode in ('loose','strict'):
            keys=[f'rep2/{task}_{mode}/{arm}' for arm in ('armA_rep2','noxr_rep2','armC_rep2','D_rep2')]
            assert all(input_sets[k]==input_sets[keys[0]] for k in keys)
    accepted=[r for r in rows if r['saved_success']]
    main=[r for r in accepted if r['family']=='main']
    structure={}
    for group in ('single_loose','single_strict','multi_loose','multi_strict'):
        typ,mode=group.split('_')
        rr=[r for r in main if r['setting'].endswith(mode) and (int(r['setting'].split('_')[0])<200)==(typ=='single')]
        sims=[r['morgan_tanimoto'] for r in rr]
        structure[group]={'n_accepted':len(rr),'median_input_output_morgan_tanimoto':statistics.median(sims),
                          'mean_input_output_morgan_tanimoto':statistics.mean(sims),
                          'sd_input_output_morgan_tanimoto':statistics.pstdev(sims),
                          'exact_murcko_matches':sum(r['exact_murcko_match'] for r in rr),
                          'empty_input_murcko':sum(r['input_murcko_empty'] for r in rr)}
    summary={'audit_date':'2026-11-29','rdkit_version':rdBase.rdkitVersion,
             'script_sha256':sha(__file__),'scope':'Saved first-success endpoints only; no LLM calls, no authentication of historical execution or failed trajectories.',
             'cells':cells,'totals':{f:{'n':sum(c['n'] for k,c in cells.items() if k.startswith(f+'/')),
                                      'success':sum(c['success'] for k,c in cells.items() if k.startswith(f+'/')),
                                      'accepted_endpoint_mismatches':sum(c['accepted_endpoint_mismatches'] for k,c in cells.items() if k.startswith(f+'/'))}
                                   for f in ('main','rep2','symC')},
             'main_source_matching':{'exact_recorded_retrieval_string_match':sum(r['retrieval_string_match'] for r in main),
                                     'no_recorded_retrieval_string_match':sum(not r['retrieval_string_match'] for r in main),
                                     'interpretation':'String equality to any recorded reference is a matching diagnostic, not authenticated generation provenance.'},
             'main_within_setting_unique_outputs':main_unique,
             'main_structure':structure,'main_pooled_median_morgan_tanimoto':statistics.median(r['morgan_tanimoto'] for r in main),
             'sources_sha256':source_hashes}
    dq=load(data/'delta_qed.json')
    attempts=[r for v in dq.values() for r in v.get('recs',[])]
    summary['qed_offline_attempts']={'attempts':len(attempts),'rules':len(dq),
        'rules_with_execution':sum(v['n_exec']>0 for v in dq.values()),
        'n_exec':sum(v['n_exec'] for v in dq.values()),'n_up':sum(v['n_up'] for v in dq.values()),
        'n_down':sum(v['n_down'] for v in dq.values()),
        'errors':dict(Counter(r.get('err','unclassified') for r in attempts if not r.get('ok')))}
    output_dir=Path(output_dir);output_dir.mkdir(exist_ok=True,parents=True)
    (output_dir/'endpoint_audit.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    fields=list(dict.fromkeys(k for row in rows for k in row))
    with (output_dir/'endpoints.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    print(json.dumps({'totals':summary['totals'],'main_source_matching':summary['main_source_matching'],
                      'within_setting_unique':sum(main_unique.values()),'main_structure':structure,
                      'qed_offline_attempts':summary['qed_offline_attempts']},ensure_ascii=False))
    if any(not r['endpoint_pass'] for r in accepted):
        raise SystemExit('Saved success endpoint mismatch; see audit output.')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--output-dir',type=Path,default=ROOT/'paper/v2/data/verification_20261129')
    run(parser.parse_args().output_dir)
