# Endpoint verification

The archive contains the 16,000 task-input records from the checkpoint audit. Each row supplies a task, input SMILES, saved winner if available and descriptor convention. The CSV includes 80 cells from the historical matrix, wave-2 four-arm study and C-designated runs. Sections S6 and S10 refer to different groups of experiments.

Three independent checks were run with Python 3.14.5 on Windows in a fresh virtual environment with access to user site packages disabled. All three completed successfully. Create and activate a fresh virtual environment, enter this directory and run:

```shell
python -m pip install -r requirements.txt
python -B verify_endpoints.py
python -B paired_endpoints.py
python -B retrieval_coverage.py
```

The verifier imports the original descriptor definitions from [revision_endpoint_audit.py](revision_endpoint_audit.py), checks its SHA-256 and recomputes every saved winner. It also checks the four-arm input sets and reproduces the representation controls in S6.1. The expected total is **14,037 confirmed successes across 16,000 records**. The [audit summary](endpoint_audit.json) contains cell totals and original checkpoint hashes. The [CSV](endpoints.csv) is sufficient for this endpoint-level check. The full checkpoint collection and online traces are outside this compact subset. The original evaluator's command-line entry point expects the original project layout. Use the command above with this package.

The [selection manifest](cell_to_run_manifest.md) documents the 28 historical cells. The [rule-bank archive](rulebanks_rellm_supplementary.zip) contains the regenerated rules. The [run-configuration record](run_config_record.md) preserves recovered invocation settings. The [restricted QED audit data](delta_qed.json) supports Section S2.3, the [boundary test suite](test_revision_endpoint_audit.py) supports the 21 fixed-pool checks in Section S3.2, and the [machine-readable benchmark matrix](table1_full_matrix.csv) accompanies Table S7. The [source/](source/) directory holds the two inspected pipeline files whose SHA-256 values are cited in Sections S3.2 and S3.3. These files accompany the [manuscript](../Manuscript.md) and [supplement](../Supplementary_Materials.md).

The paired check reproduces [18 rows of counts](paired_endpoint_counts.csv) from 24 wave-2 cells and 4,800 records. Criteria A and C are descriptor conventions; C_joint additionally requires input–output bit-fingerprint Tanimoto ≥0.4. A, B, C and D in the arm columns are configuration names. The coverage check reproduces [400 input-level retrieval labels per convention](retrieval_coverage.csv) for strict tasks 202 and 204 against the [archived diagnostic library](input_db_lists.json). Coverage in A/B/C order is 200/199/198 for task 202 and 189/173/175 for task 204. This membership list and the runtime retrieval-shard membership are separate pieces of evidence. All three commands run offline after installation. The [file hashes](../SHA256SUMS.txt) identify the shareable version of the study package.
