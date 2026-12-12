# v2/data — original project records referenced by the Supplementary Materials

The Supplementary Materials cite the following paths as original evidence locations.
Files listed below are included in this repository where their size permits.

## Included here

- `verification_20261129/` — endpoint audit summaries (endpoint_audit.json, endpoints.csv)
- `replay_verified_20261127/` — conditional-replay reconstruction code, pools, and coverage assertions
- `rule_audit_supported_scope.json`, `delta_qed.json`, `table1_full_matrix.csv`
- `retrieval_only_strict.json`, `retrieval_only_strict_fix104.json`, `overlap_103_strict.json`
- `run_config_record.md` — recovered invocation settings

## Not included (large shard records, held on the experiment server)

- `arm_records/` — 88 wave-1 arm shard files (~0.9 GB)
- `symC_records/` — C-designated shard records (~0.2 GB)
- `rep2_records/` — 96 wave-2 arm shard files (~1.1 GB)

These shard-level records exceed repository size limits. They reside on the original
experiment server (path `/home/lyw/ellm_mom_20261106/`). The Supplementary Materials
state that these paths identify the original evidence location and do not imply that
every historical artifact is included in the portable subset.
