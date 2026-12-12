# Historical run configuration record (recovered 2026-11-27)

This file records the recovered launch configuration for the ablation arms and the
convention-C reruns, extracted from the launcher scripts and runtime environment on
the execution server (lyw-Precision-3660, ~/ellm_mom_20261106). The historical
execution commit of the pipeline code was not recovered; these entries document the
invocation-level configuration only.

## Runtime environment (runtime.env, common to all runs)

| Key | Value |
|---|---|
| ELLM_LLM_MODEL | gpt-6.1-sol |
| ELLM_BASE_URL | https://polarhub.top/v1 |
| Python env | ~/miniconda3/envs/ellm_upstream/bin/python |
| PYTHONHASHSEED | 0 |
| Rules dir | ~/ellm_mom_20261106/upstream/ELLM-MOM/rules_regenerated_20261106 |
| ChatMol models | ~/ellm_mom_20261106/chatmol_service/models |

## Arm configuration (run_ablation_arms.sh / launcher_armC_fill.sh)

| Arm | Invocation | Semantics |
|---|---|---|
| A | `ELLM_XR_FALLBACK=0 --fix_mol 0` | first-candidate acceptance, no fallback |
| B (noxr) | `ELLM_XR_FALLBACK=0` (no --fix_mol) | full-candidate evaluation, no fallback |
| C | `--fix_mol 0` (fallback on) | first-candidate acceptance with fallback |
| C rep1 fill | `--fix_mol 0`, tag `armC_rep1` | shard completion of arm C (not an independent replicate) |
| D (archived main) | default (fallback on, no --fix_mol) | sequential parser, conditional fallback; 205 historical pre-fallback cell excluded from round-1 interaction |
| D rep2 / C-designated runs | default (fallback on, no --fix_mol) | sequential parser, full fallback, post-fix executor family |

All arms run `main_new.py --task <t> --rules_dir <RULES>` per shard (1–4),
with checkpoint surgery (8 attempts, ≤5 unresolvable per shard) and the call
counter `ELLM_CALL_COUNTER=calls_arm_<tag>_shard<s>.jsonl`.

## Convention-C reruns (launcher_symC.sh + launcher_symC_all.sh)

| Key | Value |
|---|---|
| Tags | symC (202/204), symC_all (remaining 24 settings) |
| Tasks | symC: 202, 204 (loose + strict; 200 molecules each); symC_all: 101–108, 201, 203, 205, 206 (loose + strict) |
| Evaluator | `ELLM_EVAL_CONVENTION=C` (both sides aromatic, standard RDKit) |
| Fallback | default on (full mode: X_R appended from round 2); no `--fix_mol`, full-candidate evaluation |
| Rules | rules_regenerated_20261106 (same as the arm experiments) |
| Budget | checkpoint surgery per shard, 8 attempts, ≤5 unresolvable per shard (same as the main matrix) |
| Environment | runtime.env (gpt-6.1-sol, polarhub relay); PYTHONHASHSEED=0 |
| Launchers | launcher_symC.sh (202/204), launcher_symC_all.sh (24 settings); both launched 2026-11-27 |
| Records | task_<t>_symC_<mode>_shard<s>.json — 16 files, downloaded to paper/v2/data/symC_records/; task_<t>_symC_all_<mode>_shard<s>.json — 96 files, downloaded to paper/v2/data/symC_all_records/ |
| Call ledger | calls_symC_symC_shard<s>.jsonl, calls_symC_all_symC_all_shard<s>.jsonl (server) |

The symC_all launcher (2026-11-27 18:58 EST) ran after the executor semantic fixes were
patched into the server copy (parse_chemform_tool.py and rulebook_tool.py, 2026-11-27 10:18
EST; main_new.py unchanged since 2026-11-24). The C runs therefore use the post-fix executor,
the full-fallback protocol, and convention C, whereas the archived main matrix used the
pre-fix executor, conditional fallback, and convention A: the two sets differ in more than the
evaluator convention.

## Arm rep2 repetitions (launcher_arms_rep2.sh + launcher_D_rep2.sh + launcher_C_rep2_fill.sh)

| Key | Value |
|---|---|
| Tags | armA_rep2, noxr_rep2 (B), armC_rep2 (C), D_rep2 (D) |
| Tasks | 202, 203, 205 (loose + strict) |
| Protocol | same specified surgery budget, environment and rule banks; not an identical protocol to round 1. All rep2 arms use the post-fix executor, and D uses full fallback plus full-candidate evaluation. The archived round-1 D cells use conditional fallback. |
| Completion | armA_rep2 and noxr_rep2 COMPLETE for all 12 shard tasks each (2026-11-27, second launch 22:40 EST); D_rep2 COMPLETE for all 12 shard tasks (2026-11-28 09:35-12:06 EST, launcher_D_rep2.sh); armC_rep2 initially FAILED for 11 of 12 shard tasks (partial cells 202:25, 203:73, 205:19), then completed by the C_rep2 fill launch (2026-11-28 12:10-17:05 EST, launcher_C_rep2_fill.sh, auto-started by watcher_C_after_D.sh after D finished) |
| Balance protection | main_new.py exits with code 2 on balance/quota errors; both 11-28 launchers stop all shard tasks and write a BALANCE_STOPPED marker on code 2 |
| Records | task_<t>_<tag>_<mode>_shard<s>.json on the server, downloaded to paper/v2/data/rep2_records/ (96 shard files, all four arms, 200 per cell) |

All 24 second-round cells are complete at 200 molecules per cell; per-cell counts are in
rep2_summary.json, and the second-round interaction D−B−C+A is reported in Table S3b.

First-round per-molecule records for all 18 arm cells (A/B/C x 202/203/205 x loose/strict) are
in paper/v2/data/arm_records/ (88 shard files); 202/203 C use the completed armC_rep1 shards,
and 205 C uses 77/200 loose and 36/200 strict.

## Provenance boundary

- Source-code commit hashes for the executing pipeline version were not recorded
  at run time and cannot be reconstructed from these launcher entries.
- The API key and server-side configuration are not part of this record.

## Executor semantic fixes (2026-11-27)

Two defects in the rule executor were fixed on the server copy (shard1, ellm_upstream env):

1. Ambiguous free-text tokens `CN` and `CHO` are no longer parsed as bare SMILES
   (the SMILES reading of `CN` is methylamine, not a nitrile). Resolution now raises
   ValueError; the rule is dropped instead of being silently mis-executed. Nitriles
   require the explicit form `C#N`.
2. Substituent description matching now uses word boundaries (previously
   substring matching mis-resolved `methylamine` to `Dimethylamine oxide`).

Files patched (sha256 after patch):

- utils/process_drug_utils/parse_chemform_tool.py
  `1c1b66f228c513ace9f7af7dba500b642992da8686eb18cdd30e35739e6e9521`
- utils/rulebook_tool.py
  `8647bfb9febe2285b62e576e624a2a3099823fbee75bb2ee9879fc336a191c91`

Historical run records are unaffected; the fix applies to future rule execution.
Verification: `CN`/`CHO` blocked with ValueError; `C#N` resolves to itself;
`methylamine` resolves to methylamine (PubChem), not Dimethylamine oxide.

## Source hashes of the executing pipeline (recovered 2026-11-27)

- main_new.py `2d7d1d729248dbe8cafe8fc44608079cdae239258ba0c441ad9f6471627f8ec9`
- utils/process_drug_utils/moledit_evaltool.py `98fb0325253bc69b06f394e5a1dd5dff13fb89ddf8913dfeb3c396d1d32eaad3`
- utils/process_drug_utils/mol_parsetool.py `c01e7860692e60e522fd67f21987bb08a1ec904a12e7dd47464dbc2c49458a59`

These are the hashes of the server-side code as of 2026-11-27 (post-fix); they are
not certified as the byte-identical code of the original runs.

## Per-molecule arm records (downloaded 2026-11-27)

- paper/v2/data/arm_records/: 88 shard files covering all 18 arm-setting cells
  (A/B/C x 202/203/205 x loose/strict) at 200 molecules each; 202/203 C use the
  completed armC_rep1 shards.
- paper/v2/data/symC_records/: 16 shard files for the convention-C reruns
  (202/204 x loose/strict, 200 molecules each).
- paper/v2/data/symC_all_records/: 96 shard files for the remaining 24 settings
  (101-108, 201, 203, 205, 206 x loose/strict, 200 molecules each).

## Local verification boundary (2026-11-29)

The delivered five pipeline source files differ from the recovered server hashes above; see `verification_20261129/package_checks.json`. The local evaluator unconditionally Kekulizes inputs and does not implement the documented C switch. The sequential parser also changes failed-round continuation selection. Invocation records must not be interpreted as byte-identical historical source or acceptance-only controls.

The separately named revision endpoint verifier implements explicit A/B/C descriptor calculations and fixed-pool first/sequential and conditional/full acceptance specifications. It verifies saved endpoints, not historical online stopping, continuation, or failure decisions. It is not a complete recovered online optimizer.
