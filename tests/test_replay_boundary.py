"""Regression tests for source selection and conditional candidate replay."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import p04_replay_abcd as replay


def sample(smi, candidate=None, round_id=0):
    selected = [] if candidate is None else [{"success": True, "new_smiles": candidate}]
    return (f">>>>> Sample 1: {smi}\n----- round_index:{round_id}\n"
            + "【rulebank】" + json.dumps({"selected": selected}) + "\n")


class ReplayBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.previous_run = replay.RUN
        replay.RUN = Path(self.tmp.name)

    def tearDown(self):
        replay.RUN = self.previous_run
        self.tmp.cleanup()

    def record(self, shard, smi, log=None):
        folder = replay.RUN / f'shard{shard}' / 'results'
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'task_202_strict.json').write_text(json.dumps({smi: {"retrieval_conversation": []}}))
        if log is not None:
            (folder / 'task_202_strict.log').write_text(log, encoding='utf-8')

    def test_later_shards_are_loaded(self):
        for shard in range(1, 5):
            self.record(shard, f'input{shard}', sample(f'input{shard}', f'candidate{shard}'))
        pools, _ = replay.per_molecule_pools(202, 'strict')
        self.assertEqual(sum(bool(p['edits']) for p in pools.values()), 4)
        self.assertTrue(all(p['replay_eligible'] for p in pools.values()))

    def test_true_empty_pool_is_distinct_from_missing_log(self):
        self.record(1, 'empty', sample('empty'))
        self.record(2, 'missing')
        pools, _ = replay.per_molecule_pools(202, 'strict')
        self.assertTrue(pools['empty']['replay_eligible'])
        self.assertEqual(pools['empty']['edits'], {})
        self.assertFalse(pools['missing']['replay_eligible'])
        self.assertEqual(pools['missing']['log_status'], 'missing_log')

    def test_attempts_are_not_merged(self):
        text = sample('input', 'first', 0) + sample('input', 'second', 1)
        self.record(1, 'input', text)
        pools, _ = replay.per_molecule_pools(202, 'strict')
        self.assertEqual(pools['input']['edits'], {1: ['second']})
        self.assertEqual(pools['input']['attempt_count'], 2)
        self.assertFalse(pools['input']['replay_eligible'])

    def test_duplicate_record_input_is_rejected(self):
        self.record(1, 'duplicate')
        self.record(2, 'duplicate')
        with self.assertRaisesRegex(ValueError, 'Duplicate input'):
            replay.load_records_tagged(202, 'strict')

    def test_duplicate_log_input_is_rejected(self):
        self.record(1, 'first', sample('first', 'candidate'))
        self.record(2, 'second', sample('first', 'another'))
        with self.assertRaisesRegex(ValueError, 'multiple log shards'):
            replay.per_molecule_pools(202, 'strict')

    def test_flat_layout(self):
        (replay.RUN / 'task_202_strict_s1.json').write_text(json.dumps({'input': {}}))
        (replay.RUN / 'task_202_strict_s1.log').write_text(sample('input', 'candidate'), encoding='utf-8')
        pools, _ = replay.per_molecule_pools(202, 'strict')
        self.assertEqual(pools['input']['edits'], {0: ['candidate']})

    def test_ambiguous_layout_is_rejected(self):
        self.record(1, 'input')
        (replay.RUN / 'task_202_strict_s1.json').write_text('{}')
        with self.assertRaisesRegex(ValueError, 'Ambiguous source layout'):
            replay.load_records_tagged(202, 'strict')

    def test_empty_eligible_subset_has_no_nan(self):
        self.record(1, 'input')
        result = replay.replay_setting(202, 'strict')
        self.assertEqual(result['n_evaluable'], 0)
        self.assertEqual(result['excluded_missing_log'], 1)
        self.assertIsNone(result['replay']['D']['rate'])
        self.assertIsNone(replay.bootstrap_ci([])['ci95'])

    def test_paired_lengths_must_match(self):
        with self.assertRaises(ValueError):
            replay.mcnemar([True], [])

    def test_candidate_order_is_preserved(self):
        text = sample('input', 'first') + '【rulebank】' + json.dumps(
            {'selected': [{'success': True, 'new_smiles': 'second'}]})
        self.assertEqual(replay.parse_edits_per_round(text)['input'][0], ['first', 'second'])

    def test_runlog_multiple_is_excluded_and_counted(self):
        # Results-log block missing, process-log recovery finds two ind blocks:
        # the molecule must be excluded as runlog_multiple and counted in
        # excluded_multiple_attempts, keeping the conservation identity.
        self.record(1, 'input')
        body = '{"property" not valid json}'
        ind = 'ind:1, input《《《《《《《《《《' + body + '\n'
        (replay.RUN / 'task_202_shard1.run.log').write_text(ind + ind, encoding='utf-8')
        pools, recs = replay.per_molecule_pools(202, 'strict')
        self.assertEqual(pools['input']['log_status'], 'runlog_multiple')
        self.assertFalse(pools['input']['replay_eligible'])
        result = replay.replay_setting(202, 'strict', pools=(pools, recs))
        self.assertEqual(result['n_evaluable'], 0)
        self.assertEqual(result['excluded_multiple_attempts'], 1)
        self.assertEqual(result['excluded_missing_log'], 0)
        self.assertEqual(result['n_evaluable'] + result['excluded_multiple_attempts']
                         + result['excluded_missing_log'], result['n_recorded'])

    def test_runlog_single_is_eligible(self):
        self.record(1, 'input')
        (replay.RUN / 'task_202_shard1.run.log').write_text(
            'ind:1, input《《《《《《《《《《{"property" not valid json}\n', encoding='utf-8')
        pools, _ = replay.per_molecule_pools(202, 'strict')
        self.assertEqual(pools['input']['log_status'], 'runlog_single')
        self.assertTrue(pools['input']['replay_eligible'])


if __name__ == '__main__':
    unittest.main()
