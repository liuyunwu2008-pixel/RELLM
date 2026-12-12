# RELLM — Repairing the Evaluation Stage of Rule-Based LLM Molecular Optimization

This repository contains the experimental code for the paper *"Repairing the evaluation stage of rule-based LLM molecular optimization."*
The method improves the evaluation stage of the ELLM-MOM framework (*From knowledge to rules: LLM-based molecular optimization*):
it fixes the candidate-evaluation semantics (evaluate all candidates instead of a fixed first one), adds a retrieved-candidate (XR) fallback mechanism, and ships the accompanying diagnostic and repair tooling.

Upstream source: `ZianSongsbused/ELLM-MOM@ac5563cd`. Local modifications and reproduction boundaries are documented in
`upstream/ELLM-MOM/SOURCE_CHANGES.md` (**required reading**: regenerated resources such as rulebooks are explicitly labeled and are not presented as the authors' original resources).

## Directory Layout

```
.
├── main_new.py                  # Main experiment program (LLM molecular optimization pipeline with checkpointing)
├── upstream/ELLM-MOM/           # Upstream code + utils/ + rules_regenerated_20261106/ rulebooks
├── chatmol_service/             # ChatMol molecule-editing service (rebuilt MolT5 version + original-weight adapter)
├── chatmol_original/            # Original ChatMol inference code
├── run_full_matrix.sh           # Full-matrix launcher: 14 tasks × 4 shards
├── run_ablation_arms.sh         # 2×2 ablation launcher (arms A/B/C/D)
├── run_noxr_single.sh / run_noxr_multi.sh   # w/o-XR ablation (single-/multi-property)
├── run_repair.sh / run_repair_one.sh        # Failed-molecule repair reruns
├── launcher_C_rep2_fill.sh / launcher_D_rep2.sh / watcher_C_after_D.sh  # Wave-2 four-arm reruns (server launchers)
├── launcher_p0fix.sh / launcher_p2_beam.sh / launcher_p3_constr.sh      # Post-fix full fallback, beam-width, and structure-gate experiments
├── launcher_reps.sh             # Repeated-run launcher (six strict cells, S10.7)
├── experiments_20261130/        # 2026-11-30 experiment package (launcher_p0b/p1/p1b/p4/p4b/p4c/p204full/p206fix,
│                                #   collect_p0b.py, p4_retrieval_only*.py, start_chatmol.sh, watch_p0b.sh)
├── check_done.py / checkpoint_surgery.py / surgery_failed_rerun.py  # Completion checks and checkpoint surgery
├── collect_arms_results.py      # Automatic ablation-result collection and statistics
├── retrieval_only_baseline.py / retrieval_only_strict.py  # Retrieval-only baselines
├── generate_rules_v2.py / verify_rules_v2.py / merge_rules_v2.py      # Rulebook v2 pipeline
├── generate_qed_rules_v2.py / verify_qed_rules.py / merge_qed_rules.py # QED directionality-verification pipeline
├── p0_relabel.py / p0_build_final.py          # Success-label relabeling analysis (zero-LLM reanalysis)
├── watchdog_llm.py / monitor_channel.py       # Hang watchdog and channel monitoring
├── runtime.env.example          # Environment-variable template (copy to runtime.env and fill in your key)
├── req_ellm_*.txt               # Dependency lists for the 4 conda environments
└── task103_input_mols.json      # Example input molecules for task 103
```

## Environment Requirements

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
# Edit runtime.env; at minimum fill in:
#   ELLM_API_KEY        API key for the LLM gateway
#   ELLM_BASE_URL / ELLM_LLM_MODEL    LLM service endpoint and model name
#   ELLM_RULES_DIR      Rulebook directory
#   CHATMOL_MODEL_ROOT  ChatMol model checkpoint path
```

Note: `runtime.env` contains secrets, is listed in `.gitignore`, and must not be committed.

## Quick Start

1. **Start the ChatMol molecule-editing service** (port 8001):
   ```bash
   cd chatmol_service && python app.py    # rebuilt MolT5 version; original weights: app_original.py
   ```

2. **Prepare the retrieval database** (data files are not included in this repository; download them yourself or obtain them from the upstream repository):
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

### Key Arguments of main_new.py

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

## Checkpointing and Failure Repair

- **check_done.py**: validates shard completion (done flag + bad-molecule cap + ckpt/json consistency)
- **checkpoint_surgery.py**: removes failed-molecule records and resets the done flag for reruns
- **surgery_failed_rerun.py**: full surgery under a stricter criterion (no round with `answer=True`)
- The main program logs per-molecule exceptions, skips them, and keeps the process alive; checkpoints are written atomically per molecule.

## Rulebook Pipelines

- **v2 pipeline** (shortcoming-oriented generation + LLM verification + merge):
  `bash run_rules_v2_pipeline.sh`
- **QED pipeline** (directionality verification: drop direction-wrong rules, then merge):
  `bash run_qed_v2_pipeline.sh`
- Generated rulebooks must carry the `regenerated_not_author_original` provenance and must not be presented as the authors' original rulebooks (see `SOURCE_CHANGES.md`).

## Reproduction Boundaries (Important)

1. This repository **does not include experimental data or model checkpoints** (retrieval-library CSVs, embedding models, ChatMol weights, `.pt` files); prepare them yourself. The 14-task data reported in the paper resides on the original experiment server.
2. `rules_regenerated_20261106/` is a regenerated rulebook (Supplementary File S1 of the paper); provenance is labeled.
3. `chatmol_service/` is a rebuilt MolT5 service; `app_original.py` is an adapter for the original weights (requires the official ChatMol checkpoints).
4. Fixes made during the experiments are recorded in `SOURCE_CHANGES.md` (including the `fix_mol` default-value bug, the XR fallback mechanism, the task-206 direction correction, etc.).
