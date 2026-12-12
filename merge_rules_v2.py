"""Merge verified v2 rules for a property into the production rule bank:
keep all old rules (breadth) + add verified v2 rules (quality), dedup."""
import json
import shutil
import sys
from pathlib import Path

CURRENT_DIR = Path("/home/lyw/ellm_mom_20261106/upstream/ELLM-MOM/rules_regenerated_20261106")
SHARD_DIR = Path("/home/lyw/ellm_mom_20261106/ellm_run_shards")

prop = sys.argv[1] if len(sys.argv) > 1 else "logp"
verified_path = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(
    f"/home/lyw/ellm_mom_20261106/rules_v2_20261108/{prop}_verified.json")

rebuild = len(sys.argv) > 3 and sys.argv[3] == '--rebuild'
if rebuild:
    bak_path = CURRENT_DIR / f"{prop}.json.bak_20261108"
    cur_path = CURRENT_DIR / f"{prop}.json"
    cur = json.loads(bak_path.read_text(encoding="utf-8")) if bak_path.exists() else json.loads(cur_path.read_text(encoding="utf-8"))
else:
    cur_path = CURRENT_DIR / f"{prop}.json"
    cur = json.loads(cur_path.read_text(encoding="utf-8"))
new = json.loads(verified_path.read_text(encoding="utf-8"))

backup = cur_path.with_name(f"{prop}.json.bak_20261108")
if not backup.exists():
    shutil.copy2(cur_path, backup)

old_rules = cur["rules"]
new_rules = new["rules"]
seen = {(r["edit_op"], tuple(r["smarts_trigger"])) for r in old_rules}
new_only = [r for r in new_rules if (r["edit_op"], tuple(r["smarts_trigger"])) not in seen]

merged = {
    "rules": old_rules + new_only,
    "provenance": {
        "kind": "regenerated_not_author_original",
        "merged_utc": new["provenance"]["verified_utc"],
        "strategy": f"old_{len(old_rules)} (breadth) + verified_{len(new_only)} (quality), dedup",
        "verification": new["provenance"],
        "backup": str(backup),
    },
}
cur_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
for s in (1, 2, 3, 4):
    shutil.copy2(cur_path, SHARD_DIR / f"shard{s}" / "rules_regenerated_20261106" / f"{prop}.json")
print(f"{prop}: old {len(old_rules)} + new verified {len(new_only)} -> {len(merged['rules'])}; "
      f"backup {backup.name}; synced to shard1-4")
