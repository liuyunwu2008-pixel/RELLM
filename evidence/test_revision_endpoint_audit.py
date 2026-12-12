import tempfile
import unittest
from pathlib import Path
from revision_endpoint_audit import accept_candidates, evaluate, load

class EndpointTests(unittest.TestCase):
    def test_zero_threshold_is_strict(self):
        self.assertFalse(evaluate('CC','CC',107,'loose','C')[0])
    def test_strict_threshold_is_not_inclusive(self):
        self.assertFalse(evaluate('CC','CCO',107,'strict','C')[0])
    def test_multiple_properties_are_joint(self):
        self.assertFalse(evaluate('CC','CCO',202,'loose','C')[0])
    def test_invalid_smiles_fails(self):
        with self.assertRaises(ValueError):evaluate('not_smiles','CCO',107,'loose','C')
    def test_invalid_convention_fails(self):
        with self.assertRaises(ValueError):evaluate('CC','CCO',107,'loose','X')
    def test_first_candidate_misses_later_success(self):
        self.assertFalse(accept_candidates('CC',['CCC','CCO'],None,107,'loose','C','first')['success'])
        self.assertTrue(accept_candidates('CC',['CCC','CCO'],None,107,'loose','C')['success'])
    def test_first_success_stops_evaluation(self):
        r=accept_candidates('CC',['CCO','CCN'],None,107,'loose','C')
        self.assertEqual((r['winner'],r['evaluated']),('CCO',1))
    def test_no_fallback_in_round_one(self):
        self.assertFalse(accept_candidates('CC',[],'CCO',107,'loose','C')['success'])
    def test_full_fallback_after_failed_edits(self):
        self.assertTrue(accept_candidates('CC',['CCC'],'CCO',107,'loose','C',round_number=2)['success'])
    def test_conditional_fallback_requires_empty_list(self):
        self.assertFalse(accept_candidates('CC',['CCC'],'CCO',107,'loose','C',fallback='conditional',round_number=2)['success'])
        self.assertTrue(accept_candidates('CC',[],'CCO',107,'loose','C',fallback='conditional',round_number=2)['success'])
    def test_first_candidate_blocks_appended_reference(self):
        self.assertFalse(accept_candidates('CC',['CCC'],'CCO',107,'loose','C',evaluation='first',round_number=2)['success'])
    def test_fallback_off(self):
        self.assertFalse(accept_candidates('CC',[],'CCO',107,'loose','C',fallback='off',round_number=2)['success'])
    def test_empty_pool_has_no_implicit_successor(self):
        r=accept_candidates('CC',[],None,107,'loose','C')
        self.assertEqual(r,{'success':False,'winner':None,'channel':None,'evaluated':0})
    def test_empty_molecule_is_rejected(self):
        with self.assertRaises(ValueError):evaluate('', 'CCO',107,'loose','C')
    def test_empty_candidates_do_not_block_conditional_fallback(self):
        r=accept_candidates('CC',['',None],'CCO',107,'loose','C',fallback='conditional',round_number=2)
        self.assertEqual(r['winner'],'CCO')
    def test_same_input_string_is_filtered_before_acceptance(self):
        r=accept_candidates('c1ccc2ccccc2c1',['c1ccc2ccccc2c1'],None,102,'loose','A')
        self.assertFalse(r['success']);self.assertEqual(r['evaluated'],0)
    def test_input_identical_edit_enables_conditional_fallback_after_filtering(self):
        r=accept_candidates('CC',['CC'],'CCO',107,'loose','C',fallback='conditional',round_number=2)
        self.assertEqual(r,{'success':True,'winner':'CCO','channel':'retrieved-reference','evaluated':1})
    def test_invalid_task_is_rejected_for_empty_pool(self):
        with self.assertRaises(ValueError):accept_candidates('CC',[],None,999,'loose','C')
    def test_round_zero_rejected(self):
        with self.assertRaises(ValueError):accept_candidates('CC',[],None,107,'loose','C',round_number=0)
    def test_duplicate_keys_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a.json';p.write_text('{"a":1,"a":2}')
            with self.assertRaises(ValueError):load(p)
    def test_convention_changes_logp_only_by_explicit_choice(self):
        a=evaluate('c1ccc2ccccc2c1','c1ccc2ccccc2c1',102,'loose','A')[1]['logp']
        b=evaluate('c1ccc2ccccc2c1','c1ccc2ccccc2c1',102,'loose','B')[1]['logp']
        c=evaluate('c1ccc2ccccc2c1','c1ccc2ccccc2c1',102,'loose','C')[1]['logp']
        self.assertNotEqual(a,0);self.assertEqual(b,0);self.assertEqual(c,0)

if __name__=='__main__':unittest.main()
