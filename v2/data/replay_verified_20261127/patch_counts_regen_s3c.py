"""Validate saved replay denominators and regenerate Table S3c.

This is bookkeeping, not a new replay or a raw-log reconstruction. All saved
arm hit counts are preserved. Defaults are relative to this script, not cwd.
Historical generating-code identity is kept separate from present source hashes.
"""
import argparse
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = Path(__file__).resolve().parents[4]
PROTOCOLS = ('cond_A', 'cond_B', 'cond_C', 'full_A')
SETTINGS = {f'{task}_{mode}' for task in (*range(101, 109), *range(201, 207))
            for mode in ('loose', 'strict')}
SINGLE = {'single_attempt', 'runlog_single'}
MULTIPLE = {'multiple_attempts', 'runlog_multiple'}
STATUSES = SINGLE | MULTIPLE | {'missing_log'}


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'Duplicate JSON key: {key}')
        result[key] = value
    return result


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique_object)


def validate_and_patch(saved, pools):
    """Validate the full 28 x 4 matrix before changing any output file."""
    if set(saved['settings']) != SETTINGS or set(pools) != SETTINGS:
        raise ValueError('Expected all 28 settings in both results and pool provenance')
    result = deepcopy(saved)
    totals = Counter()
    statuses = Counter()
    changed = []
    for key in sorted(SETTINGS):
        records = pools[key]
        if len(records) != 200:
            raise ValueError(f'{key}: expected 200 unique recorded inputs')
        count = Counter(v.get('log_status') for v in records.values())
        if set(count) - STATUSES:
            raise ValueError(f'{key}: unsupported log status {set(count) - STATUSES}')
        for record in records.values():
            if record.get('replay_eligible') is not (record['log_status'] in SINGLE):
                raise ValueError(f'{key}: replay eligibility contradicts log status')
        statuses.update(count)
        eligible = sum(count[s] for s in SINGLE)
        multiple = sum(count[s] for s in MULTIPLE)
        missing = count['missing_log']
        if set(result['settings'][key]) != set(PROTOCOLS):
            raise ValueError(f'{key}: expected exactly four protocol cells')
        for protocol in PROTOCOLS:
            cell = result['settings'][key][protocol]
            if cell['n_recorded'] != 200 or cell['n_evaluable'] != eligible:
                raise ValueError(f'{key}/{protocol}: saved denominator differs from status counts')
            if eligible + multiple + missing != cell['n_recorded']:
                raise ValueError(f'{key}/{protocol}: denominator conservation failed')
            if set(cell['replay']) != set('ABCD'):
                raise ValueError(f'{key}/{protocol}: expected four replay arms')
            for name, arm in [*cell['replay'].items(), ('saved_D', cell['real_D'])]:
                hits = arm['hits']
                if type(hits) is not int or not 0 <= hits <= eligible:
                    raise ValueError(f'{key}/{protocol}/{name}: invalid hit count')
                if eligible and abs(arm['rate'] - round(100 * hits / eligible, 1)) > 1e-9:
                    raise ValueError(f'{key}/{protocol}/{name}: rate disagrees with hits')
            if cell['real_D']['n'] != eligible:
                raise ValueError(f'{key}/{protocol}: saved D denominator differs')
            for field, value in [('excluded_multiple_attempts', multiple),
                                 ('excluded_missing_log', missing)]:
                if cell[field] != value:
                    changed.append([key, protocol, field, cell[field], value])
                    cell[field] = value
        totals.update(recorded=200, evaluable=eligible,
                      excluded_multiple=multiple, excluded_missing=missing)
    return result, dict(totals), statuses, changed


def render_tables(result, statuses):
    rows = []
    for key in sorted(SETTINGS):
        cell = result['settings'][key]['cond_A']
        rows.append([key, cell['n_evaluable'], cell['excluded_multiple_attempts'],
                     cell['excluded_missing_log'], cell['replay']['D']['hits'], cell['real_D']['hits']])
    retained = [r[1] for r in rows]
    foot = (
        f"Across {sum(statuses.values()):,} task-input records, {statuses['single_attempt']:,} "
        f"have one results-log attempt and {statuses['runlog_single']:,} have one recovered process-log attempt. "
        f"The replay excludes {sum(statuses[s] for s in MULTIPLE):,} repeated-attempt records "
        f"({statuses['multiple_attempts']:,} results-log plus {statuses['runlog_multiple']:,} process-log) "
        f"and {statuses['missing_log']:,} missing-log records. Retained sample sizes range from "
        f"{min(retained)} to {max(retained)}. This table preserves saved replay hit counts. "
        "Its bookkeeping provenance separates unverified historical generating-code identity from "
        "current reproduction-code hashes and postprocessing hashes. Reconstructed pools remain "
        "incomplete; no online causal or significance claim follows from this selected subset."
    )
    header = ['Setting', 'Retained', 'Multiple attempts excluded', 'Missing log excluded',
              'Replayed D successes', 'Saved D successes']
    md = ['| ' + ' | '.join(header) + ' |', '|---|---:|---:|---:|---:|---:|']
    md += ['| ' + ' | '.join(map(str, row)) + ' |' for row in rows]
    tex = [' & '.join(header) + r' \\']
    tex += [' & '.join(map(str, row)) + r' \\' for row in rows]
    return '\n'.join(md) + '\n\n' + foot + '\n', '\n'.join(tex) + '\n\n' + foot + '\n'


def regenerate(input_dir=HERE, output_dir=None):
    input_dir = Path(input_dir).resolve()
    output_dir = Path(output_dir).resolve() if output_dir is not None else input_dir
    result_path = input_dir / 'p04_replay_results.json'
    pool_path = input_dir / 'replay_pool_provenance.json'
    saved, pools = read_json(result_path), read_json(pool_path)
    result, totals, statuses, changed = validate_and_patch(saved, pools)
    provenance = result.setdefault('provenance', {})
    legacy = provenance.setdefault('legacy_metadata', {})
    for field in ('source_sha256', 'evaluator_sha256', 'regeneration_note'):
        if field in provenance:
            legacy[field] = provenance.pop(field)
    provenance['historical_generation'] = {
        'status': 'Historical generating-code identity is not authenticated.',
        'reported_run_date': '2026-11-27',
        'scope': 'Existing hit counts for all four protocols are preserved, not regenerated by this script.',
        'legacy_hash_meaning': 'Previously overwritten source/evaluator hashes identify then-current code, not certified original generator bytes.',
    }
    provenance['current_reproduction_code'] = {
        name: {'path': str(path.relative_to(PROJECT)).replace('\\', '/'), 'sha256': sha256(path)}
        for name, path in [('replay', PROJECT / 'RELLM/p04_replay_abcd.py'),
                           ('evaluator', PROJECT / 'RELLM/review_common.py')]
    }
    provenance['current_reproduction_code_scope'] = 'Reference hashes only; no replay/evaluator execution by this postprocessor.'
    provenance.setdefault('postprocessing_history', []).append({
        'operation': 'Status-derived exclusion counts and S3c table regeneration; all hit counts preserved.',
        'at_utc': datetime.now(timezone.utc).isoformat(),
        'input_result_sha256': sha256(result_path),
        'input_pool_sha256': sha256(pool_path),
        'postprocessor_sha256': sha256(Path(__file__).resolve()),
        'changed_count_fields': changed,
    })
    provenance['matrix_conservation'] = totals
    provenance['selection'] = ('Exclude missing logs and repeated attempts from results or process logs; '
                               'do not merge attempts; multiple-attempt counts include runlog_multiple.')
    md, tex = render_tables(result, statuses)
    # All input validation and rendering finish before any output is written.
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / 'p04_replay_results.json').write_text(
        json.dumps(result, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    (output_dir / 's3c_new_table.md').write_text(md, encoding='utf-8')
    (output_dir / 's3c_new_tex.txt').write_text(tex, encoding='utf-8')
    return {'output_dir': str(output_dir), 'validated_protocol_cells': 112,
            'changed_count_fields': len(changed), 'matrix_conservation': totals}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input-dir', type=Path, default=HERE)
    parser.add_argument('--output-dir', type=Path,
                        help='Defaults to input-dir. Use a new directory to preserve the input artifact.')
    args = parser.parse_args()
    print(json.dumps(regenerate(args.input_dir, args.output_dir), ensure_ascii=False))


if __name__ == '__main__':
    main()
