# Cell-to-run manifest

This manifest selects the final RELLM cells in main Table 2 and the corresponding Table 1 columns. Counts were checked against saved checkpoint answer flags on all 28 settings; this is not a new optimization run. The execution commit of each historical run is not established. Exact checkpoint paths and present-file hashes are in v2/data/revision_evidence_manifest.json.

| Setting | Selected source | n | Success | Rate (%) |
|---|---|---:|---:|---:|
| 101_loose | original main records | 200 | 195 | 97.5 |
| 101_strict | original main records | 200 | 191 | 95.5 |
| 102_loose | original main records | 200 | 199 | 99.5 |
| 102_strict | original main records | 200 | 198 | 99.0 |
| 103_loose | original main records | 200 | 157 | 78.5 |
| 103_strict | original main records | 200 | 77 | 38.5 |
| 104_loose | original main records | 200 | 199 | 99.5 |
| 104_strict | original main records | 200 | 199 | 99.5 |
| 105_loose | original main records | 200 | 187 | 93.5 |
| 105_strict | original main records | 200 | 160 | 80.0 |
| 106_loose | original main records | 200 | 200 | 100.0 |
| 106_strict | original main records | 200 | 200 | 100.0 |
| 107_loose | original main records | 200 | 200 | 100.0 |
| 107_strict | original main records | 200 | 200 | 100.0 |
| 108_loose | original main records | 200 | 199 | 99.5 |
| 108_strict | original main records | 200 | 184 | 92.0 |
| 201_loose | original main records | 200 | 199 | 99.5 |
| 201_strict | original main records | 200 | 199 | 99.5 |
| 202_loose | original main records | 200 | 200 | 100.0 |
| 202_strict | original main records | 200 | 199 | 99.5 |
| 203_loose | original main records | 200 | 200 | 100.0 |
| 203_strict | original main records | 200 | 198 | 99.0 |
| 204_loose | original main records | 200 | 199 | 99.5 |
| 204_strict | original main records | 200 | 192 | 96.0 |
| 205_loose | fallback-active rep1 | 200 | 200 | 100.0 |
| 205_strict | fallback-active rep1 | 200 | 200 | 100.0 |
| 206_loose | original main records | 200 | 199 | 99.5 |
| 206_strict | original main records | 200 | 199 | 99.5 |

## Historical replacement

The original 205 loose/strict checkpoints had 61/200 and 30/200 successes. They are retained as historical diagnostics and excluded from the final matrix. The separate 205 rep1 contributes 200/200 in both modes. Thus 4,929 successes on 26 non-205 settings plus 400 rep1 successes give 5,329. The 205 historical D-labelled row is not a valid matched factorial cell.

## Ablations and replay

**First-round four-arm records.** Per-molecule records for all 18 arm-setting cells
(A/B/C x 202/203/205 x loose/strict) are in v2/data/arm_records/ (88 shard files, 200
molecules per cell; 202/203 C use the completed armC_rep1 shards, 205 C uses the completed
counts 77/200 loose and 36/200 strict). File hashes are in
v2/data/arm_records/manifest.json. Task 205 has no valid matched interaction estimate.

**Rep2 repetitions (complete second round).** All four arms were run (tags armA_rep2,
noxr_rep2, armC_rep2, D_rep2) at 200 molecules per cell: A/B completed 2026-11-27;
C completed by the C_rep2 fill run and D by the D_rep2 run (2026-11-28). Per-molecule
records (96 shard files) are in v2/data/rep2_records/ with per-file hashes in
rep2_records/manifest.json; per-cell counts match v2/data/rep2_summary.json, and the C rep2
inputs are per-shard subsets of the round-1 input sets. The second-round interaction
D−B−C+A is estimable on all six cells (202 loose −5.5, 202 strict +19.0, 203 loose
−5.5, 203 strict −11.0, 205 loose +38.0, 205 strict +51.0 pp). The two rounds do not
implement identical protocols (round-1 D is conditional fallback; round-2 D is full
fallback; the round-2 arms use the post-fix rule executor), so the cross-round sign
agreement is an exploratory observation, not an independent replication.

## Per-cell protocol table (task x mode x arm x round)

Fallback column: cond = retrieved reference admitted only when the rule-edit list is
empty; full = appended from round 2 unconditionally. Executor: pre = before the
2026-11-27 CN/CHO and word-boundary fixes; post = after. Evaluator convention A in all
cells; rules_regenerated_20261106 in all cells; identical input sets across arms within
each setting.

| Cell | Round | Shards | Fallback (D only; A/B have none, C full) | Executor | Launched | Input set |
|---|---|---|---|---|---|---|
| 202/203 A,B,C | 1 | arm_records/ (A: shard, B: noxr, C: shard+rep1) | C: full | pre | 2026-11-10 (C fill 11-27) | 200 per cell, shared across arms |
| 202/203 D | 1 | main-matrix checkpoints | cond | pre | 2026-11-08/09 | same 200 inputs |
| 205 A,B,C | 1 | arm_records/ | C: full | pre | 2026-11-10 | 200 per cell, shared across arms |
| 205 D | 1 | historical pre-fallback run | none | pre | 2026-11-09 | same inputs; not a valid factorial cell |
| 202/203/205 A,B | 2 | rep2_records/ armA_rep2, noxr_rep2 | none | post | 2026-11-27 (2nd launch) | 200 per cell, shared across arms |
| 202/203/205 C | 2 | rep2_records/ armC_rep2 | full | post | 2026-11-27 partial; filled 11-28 | 200 per cell, per-shard subsets of round-1 inputs |
| 202/203/205 D | 2 | rep2_records/ D_rep2 | full | post | 2026-11-28 | 200 per cell, shared across arms |

**Convention-C reruns.** Per-molecule records for all 28 settings are in
v2/data/symC_records/ (16 files; 202/204) and v2/data/symC_all_records/ (96 files; remaining
24 settings); counts are verified against the saved answer flags (Table S5b). The C runs use
the post-fix executor, full fallback, and convention C (run_config_record.md); they differ
from the archived main A matrix in more than the convention and lack a matched unrepaired
control under C.

The corrected replay is in v2/data/replay_verified_20261127/. It excludes missing log blocks and ambiguous attempts (3,293 retained; 2,271 multiple-attempt; 36 missing-log, conserved to 5,600), retains incomplete candidate pools, and reports selected-subset diagnostics. Its 205 records are the original pre-fallback run, not the final matrix rep1. Earlier replay files are historical artifacts and are not used for revised claims.

## Post-revision verification program (2026-11-30/12-01)

The verification program supports main-text Sections 5.3.1, 5.4.1, and 5.5 and
Supplementary Section S10. All cells: 200 inputs, one run, convention A, the
post-fix rule executor, regenerated hybrid banks, per-shard recovery rule.
Records live under `ellm_run_shards/shard*/results/` on the execution server;
per-cell summaries are in the collect JSON files below. Launchers, protocol
logs, and analysis scripts are archived in `RELLM/experiments_20261130/`.

| Tag | Tasks | Fallback | Continuation selection | Auxiliary generation | Cells | Launched |
|---|---|---|---|---|---|---|
| p0fix | 103, 105 | full | delta-guided | outage | 8 | 2026-11-30 |
| p0b | 103, 105 | cond | delta-guided | outage | 8 | 2026-11-30 |
| p1ctl | 103, 105 | cond | first legal | available | 8 | 2026-11-30 |
| p1b | 103, 105 | cond | delta-guided | available | 8 | 2026-11-30 |
| p2 beam1/beam4 | 103, 105 | full | delta-guided | outage | 16 | 2026-11-29 |
| p3 tau0/tau0.4 | 103, 105 | full | delta-guided | outage | 16 | 2026-11-30 |
| p4edit | 103, 105 | none | delta-guided | available | 8 | 2026-11-30 |
| p4b | 202, 204 | cond | delta-guided | available | 8 | 2026-11-30 |
| p4c | 202, 204 | none | delta-guided | available | 8 | 2026-11-30 |
| p206fix | 206 | cond | delta-guided | available | 4 | 2026-12-01 |
| p204full | 204 | full | delta-guided | available | 4 | 2026-12-01 |

The auxiliary-generation outage is a service-path defect: the serving process
resolved checkpoint paths relative to its working directory after a restart on
2026-11-29, so all generation requests failed; the pipeline treated them as an
empty auxiliary list. The service was repaired on 2026-11-30 (checkpoint
directory fixed; verified on GPU). The p1b arm documents the restored-service
baseline on 103/105; D_rep2 covers only 202/203/205, so task 204 has no
repaired-executor full-fallback run in the archived records.

Collect summaries: `p0b_collect_results.json`, `p1_collect_results.json`,
`p1b_collect_results.json`, `p4_collect_results.json`, `p4b_collect_results.json`,
`p4c_collect_results.json`, `p4_retrieval_only.json`,
`p4_retrieval_only_multi.json` (server `ellm_run_shards/`). Local analysis
documents: `paper/review/p0b_20261130.md`, `p1_20261130.md`,
`p2_beam_20261130.md`, `p3_constraint_20261130.md`, `p4_20261130.md`,
`p4_multi_20261201.md`.

File hashes identify the current package, not historical execution code.
