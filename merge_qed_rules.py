"""Merge verified QED-increase rules (v2) into the production rule bank:
keep all decrease rules from the current bank, replace all increase rules with v2 verified ones.
Backs up the current qed.json first."""
import json
import shutil
import sys
from pathlib import Path

CURRENT = Path("/home/lyw/ellm_mom_20261106/upstream/ELLM-MOM/rules_regenerated_20261106/qed.json")
SHARD_DIR = Path("/home/lyw/ellm_mom_20261106/ellm_run_shards")

verified_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/home/lyw/ellm_mom_20261106/rules_qed_v2_20261108/qed_verified.json")

cur = json.loads(CURRENT.read_text(encoding="utf-8"))
new = json.loads(verified_path.read_text(encoding="utf-8"))

old_inc = [r for r in cur["rules"] if r.get("direction") == "increase"]
old_dec = [r for r in cur["rules"] if r.get("direction") == "decrease"]
new_inc = new["rules"]

# 备份
backup = CURRENT.with_name("qed.json.bak_20261108")
shutil.copy2(CURRENT, backup)

merged = {
    "rules": old_dec + new_inc,
    "provenance": {
        "kind": "regenerated_not_author_original",
        "merged_utc": new["provenance"]["verified_utc"],
        "decrease_rules_kept_from_original": len(old_dec),
        "increase_rules_replaced": f"{len(old_inc)} -> {len(new_inc)} (v2 verified)",
        "verification": new["provenance"],
        "backup": str(backup),
    },
}
CURRENT.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")

# 同步到 4 个分片目录（流水线运行时从分片目录读规则）
for s in (1, 2, 3, 4):
    target = SHARD_DIR / f"shard{s}" / "rules_regenerated_20261106" / "qed.json"
    shutil.copy2(CURRENT, target)

print(f"merged: decrease={len(old_dec)} (kept), increase={len(old_inc)}->{len(new_inc)} (replaced)")
print(f"backup: {backup}")
print("synced to shard1-4 rules_regenerated_20261106/qed.json")
