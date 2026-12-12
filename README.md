# RELLM

Code for the paper **"Auditing candidate acceptance, retrieval and continuation in rule-based molecular optimization"** (Yunwu Liu, Wenbing Kang, Tongfeng Li, Jun Ma, Gaili Li, Qi Zhang, Lin Xi, Jing Jiang).

RELLM audits and repairs the evaluation stage of the ELLM-MOM framework (*From knowledge to rules: LLM-based molecular optimization*, KBS): it fixes candidate-evaluation semantics (evaluate all candidates instead of a fixed first one), adds a retrieved-candidate (XR) fallback with gated reference admission, and ships the diagnostic, replay, and endpoint-audit tooling used in the paper. All regenerated rule banks carry the provenance label `regenerated_not_author_original` and are not presented as the upstream authors' original resources.

Upstream source: [ZianSongsbused/ELLM-MOM](https://github.com/ZianSongsbused/ELLM-MOM). Local modifications and reproduction boundaries are documented in `upstream/ELLM-MOM/SOURCE_CHANGES.md` (**required reading**).

## Repository layout

```
.
├── main_new.py                  # Main experiment program (LLM molecular optimization pipeline with checkpointing)
├── upstream/ELLM-MOM/           # Upstream code + utils/ + rules_regenerated_20261106/ rulebooks
├── chatmol_service/             # ChatMol molecule-editing service (rebuilt MolT5 + original-weight adapter)
├── chatmol_original/            # Original ChatMol inference code
├── run_full_matrix.sh           # Full-matrix launcher: 14 tasks × 4 shards (main Tables 1–2)
├── run_ablation_arms.sh         # 2×2 ablation launcher (arms A/B/C/D)
├── run_noxr_single.sh / run_noxr_multi.sh       # w/o-XR ablation (single-/multi-property)
├── run_repair.sh / run_repair_one.sh            # Failed-molecule repair reruns
├── run_indep103.sh              # Independent task-103 test set
├── launcher_C_rep2_fill.sh / launcher_D_rep2.sh / watcher_C_after_D.sh
│                                # Wave-2 four-arm reruns (server launchers, Table S3b)
├── launcher_p0fix.sh            # Executor-fix + full-fallback rerun (103/105)
├── launcher_p2_beam.sh          # Beam-width check (1 vs 4)
├── launcher_p3_constr.sh        # Online structure gate (tau = 0 / 0.4)
├── launcher_reps.sh             # Same-input repetitions of six strict cells (Table S13)
├── experiments_20261130/        # 2026-11-30 experiment package (launcher_p0b/p1/p1b/p4/p4b/p4c/
│                                #   p204full/p206fix, collect_p0b.py, p4_retrieval_only*.py, …)
├── check_done.py / checkpoint_surgery.py / surgery_failed_rerun.py
│                                # Completion checks and checkpoint surgery
├── collect_arms_results.py      # Automatic ablation-result collection and statistics
├── retrieval_only_baseline.py / retrieval_only_strict.py   # Retrieval-only baselines
├── generate_rules_v2.py / verify_rules_v2.py / merge_rules_v2.py      # Rulebook v2 pipeline
├── generate_qed_rules_v2.py / verify_qed_rules.py / merge_qed_rules.py # QED directionality-verification pipeline
├── p0_relabel.py / p0_build_final.py      # Success-label relabeling analysis (zero-LLM reanalysis)
├── p03_205_retrieval_audit.py / p04_replay_abcd.py / p05_rule_semantics_audit.py / p06_rulebank_inventory.py
│                                # Zero-token supplementary diagnostics (S9, S10)
├── p10_medchem_metrics.py / p11_sim_threshold.py / p12_cost_stats.py / p13_three_convention_mcnemar.py
│                                # Medicinal-chemistry, similarity-threshold, cost, and paired-convention analyses
├── watchdog_llm.py / monitor_channel.py    # Hang watchdog and channel monitoring
├── tests/                       # Boundary tests for the endpoint verifier and replay accounting
├── evidence/                    # Portable evidence subset cited by the Supplementary Materials:
│                                #   rulebanks_rellm_supplementary.zip (Supplementary File S1),
│                                #   endpoint_audit.json / endpoints.csv, historical_prompts.txt,
│                                #   cell_to_run_manifest.md, retrieval_coverage.{py,csv},
│                                #   paired_endpoints.{py,csv}, input_db_lists.json, delta_qed.json,
│                                #   source/ (inspected online driver and parser), README.md (recompute instructions)
├── v2/data/                     # Small original-project records: verification_20261129/,
│                                #   replay_verified_20261127/, rule_audit_supported_scope.json,
│                                #   table1_full_matrix.csv, retrieval diagnostics, run_config_record.md
├── v2/scripts/                  # revision_endpoint_audit.py + boundary tests (current endpoint verifier)
├── review/supplementary_experiments_20261124/   # Zero-token supplementary aggregates (p03–p14 JSON)
├── runtime.env.example          # Environment-variable template (copy to runtime.env and fill in your key)
├── req_ellm_*.txt               # Dependency lists for the 4 conda environments
└── task103_input_mols.json      # Example input molecules for task 103
```

## Environment requirements

Experiments run on Linux with 4 conda environments (dependency lists in `req_ellm_*.txt`):

| Environment | Purpose |
|-------------|---------|
| `ellm_upstream` | Main LLM pipeline (Python 3.11 + langchain + rdkit) |
| `ellm_full28` | CPU search experiments (Python 3.13 + rdkit) |
| `ellm_chatmol` | ChatMol service (torch + GPU) |
| `ellm_unimol` | 3D retrieval (unimol-tools) |

## Configuration

```bash
cp runtime.env.example runtime.env
```

Fill in at minimum:

| Variable | Description |
|----------|-------------|
| `ELLM_API_KEY` | API key for the LLM gateway |
| `ELLM_BASE_URL` / `ELLM_LLM_MODEL` | LLM service endpoint and model name |
| `ELLM_RULES_DIR` | Rulebook directory |
| `CHATMOL_MODEL_ROOT` | ChatMol model checkpoint path |

**Security:** `runtime.env` contains secrets and is excluded by `.gitignore`. Never commit it, and never hardcode keys in scripts or source files; keys are read from the environment only (see `runtime.env.example`).

## Quick start

1. **Start the ChatMol molecule-editing service** (port 8001):
   ```bash
   cd chatmol_service && python app.py    # rebuilt MolT5 version; original weights: app_original.py
   ```

2. **Prepare the retrieval database** (data files are not included in this repository):
   - Place molecule-library CSVs under `upstream/ELLM-MOM/data/small_molecule/`
   - Embedding-model paths are configured in `runtime.env` (MiniLM / ChemBERTa / Mol2Vec load lazily)

3. **Run the main experiment** (14 tasks × 4 shards, with checkpointed resume):
   ```bash
   bash run_full_matrix.sh
   ```
   Single-task example:
   ```bash
   source runtime.env
   python main_new.py --task 102 --rules_dir upstream/ELLM-MOM/rules_regenerated_20261106 \
       --constraint strict --log_file results/task_102.log \
       --record_file results/task_102.json
   ```

### Key arguments of main_new.py

| Argument | Description |
|----------|-------------|
| `--task` | Task id (101–108 single-property; 201–206 multi-property, directions in `prop_direc_from_taskid`) |
| `--constraint` | `loose` (any property change counts as success) / `strict` (change must reach a threshold) |
| `--fix_mol` | Default `"false"` = evaluate all candidates and pick the best (the XR fallback relies on this); an int fixes the Nth candidate |
| `--C` | Maximum dialogue rounds per molecule (default 2) |
| `--rules_dir` | Rulebook directory (one JSON per property) |
| `--checkpoint_file` | Checkpoint path (defaults to record_file + `.ckpt.json`) |
| `--is_emb_retri` | Embedding-based retrieval (default is the tanimoto path) |

Environment switches: `ELLM_XR_FALLBACK=0` disables the XR candidate fallback (for ablations); `ELLM_LLM_TIMEOUT` per-call timeout (default 300 s); `ELLM_LLM_MAX_RETRIES` retry count.

## Reproducing the paper's experiments

| Paper result | Entry point |
|--------------|-------------|
| Main matrix, Tables 1–2 (14 tasks × loose/strict) | `run_full_matrix.sh` |
| 2×2 arm ablation (A/B/C/D) | `run_ablation_arms.sh` |
| w/o-XR ablation | `run_noxr_single.sh`, `run_noxr_multi.sh` |
| Wave-2 four-arm comparison (Table S3b) | `launcher_C_rep2_fill.sh`, `launcher_D_rep2.sh` |
| Executor-fix full-fallback rerun, 103/105 | `launcher_p0fix.sh` |
| Conditional-fallback and Δ-selection controls | `experiments_20261130/launcher_p0b.sh`, `launcher_p1.sh`, `launcher_p1b.sh` |
| Beam-width check | `launcher_p2_beam.sh` |
| Online structure gate (tau = 0/0.4) | `launcher_p3_constr.sh` |
| Direct-admission-off and retrieval comparisons | `experiments_20261130/launcher_p4.sh`, `launcher_p4b.sh`, `launcher_p4c.sh` |
| Task-204 full-admission run / task-206 intended-direction rerun | `experiments_20261130/launcher_p204full.sh`, `launcher_p206fix.sh` |
| Same-input repetitions of six strict cells (Table S13) | `launcher_reps.sh` |
| Independent task-103 test set | `run_indep103.sh` |

All launchers are server scripts: they assume the experiment directory layout on the original server (`/home/lyw/ellm_mom_20261106`), checkpoint-and-surgery resume semantics, and a balance-stop convention (exit code 2 writes a `BALANCE_STOPPED` marker instead of losing work).

## Checkpointing and failure repair

- **check_done.py**: validates shard completion (done flag + bad-molecule cap + ckpt/json consistency)
- **checkpoint_surgery.py**: removes failed-molecule records and resets the done flag for reruns
- **surgery_failed_rerun.py**: full surgery under a stricter criterion (no round with `answer=True`)
- The main program logs per-molecule exceptions, skips them, and keeps the process alive; checkpoints are written atomically per molecule.

## Rulebook pipelines

- **v2 pipeline** (shortcoming-oriented generation + LLM verification + merge): `bash run_rules_v2_pipeline.sh`
- **QED pipeline** (directionality verification: drop direction-wrong rules, then merge): `bash run_qed_v2_pipeline.sh`
- Generated rulebooks must carry the `regenerated_not_author_original` provenance and must not be presented as the authors' original rulebooks (see `SOURCE_CHANGES.md`).

## Evidence files

The Supplementary Materials cite file paths of three kinds, all of which resolve inside this repository:

- `evidence/` — the portable evidence subset (rule banks, endpoint audits, prompts, retrieval coverage, inspected source, recompute instructions in `evidence/README.md`);
- `v2/data/` and `v2/scripts/` — small original-project records (verification and replay outputs, rule-semantics aggregates, the machine-readable main matrix, the current endpoint verifier);
- `review/supplementary_experiments_20261124/` — zero-token supplementary aggregates (retrieval audit, rule inventory, medchem metrics, similarity thresholds, cost stats).

Large per-shard records are **not** included and remain on the original experiment server: `v2/data/arm_records/` (~0.9 GB), `v2/data/symC_records/` (~0.2 GB), and `v2/data/rep2_records/` (~1.1 GB); see `v2/data/README.md`. The retrieval database (`250k_rndm_zinc_drugs_clean_3.csv`) is likewise held on the server.

## Reproduction boundaries (important)

1. This repository **does not include experimental data or model checkpoints** (retrieval-library CSVs, embedding models, ChatMol weights, `.pt` files); prepare them yourself. The paper's 14-task data resides on the original experiment server.
2. `rules_regenerated_20261106/` is a regenerated rulebook (Supplementary File S1 of the paper); provenance is labeled.
3. `chatmol_service/` is a rebuilt MolT5 service; `app_original.py` is an adapter for the original weights (requires the official ChatMol checkpoints).
4. Fixes made during the experiments are recorded in `SOURCE_CHANGES.md` (including the `fix_mol` default-value bug, the XR fallback mechanism, the task-206 direction correction, and the executor exception guards).
5. A fixed-commit public release of the study has not been established; the manuscript package (manuscript, full Supplementary Materials, and the same evidence files) accompanies the paper submission.

## Citation

If you use this code or the accompanying data, please cite:

> Liu, Y., Kang, W., Li, T., Ma, J., Li, G., Zhang, Q., Xi, L., & Jiang, J. *Auditing candidate acceptance, retrieval and continuation in rule-based molecular optimization.* (manuscript)

and the upstream framework:

> *From knowledge to rules: LLM-based molecular optimization* (ELLM-MOM), https://github.com/ZianSongsbused/ELLM-MOM
