"""P0-6 (review yj.md item 7): rulebank version cross-tabulation + nomenclature.

Produces an ID-level cross table linking 119 (original regenerated increase) ->
72 (bottleneck-guided v2) -> 51 (screened) -> 19 passed / 32 rejected / 21
unverified -> 40 (verified-only bank) -> 155 (hybrid increase) -> 293 (hybrid
total, +138 decrease), plus per-property banks for the other four properties.
"""
import json
from pathlib import Path

from review_common import UP

OUT = Path("/home/lyw/ellm_mom_20261106/review_experiments")
BASE = UP / "rules_regenerated_20261106"


def load(path):
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(d, dict):
        return d.get("rules", [])
    return d


def rid_set(rules):
    return {r["id"] for r in rules}


report = {}
qed = {
    "hybrid": load(BASE / "qed.json"),
    "pre_merge": load(BASE / "qed.json.bak_20261108"),
    "v2": load(BASE / "qed.json.v2_20261108"),
    "verified_only": load(Path("/home/lyw/ellm_mom_20261106/rules_qed_v2_20261108/qed_verified.json")),
}
inc = lambda rs: [r for r in rs if r.get("direction") == "increase"]
dec = lambda rs: [r for r in rs if r.get("direction") == "decrease"]

hyb_inc, hyb_dec = inc(qed["hybrid"]), dec(qed["hybrid"])
bak_inc = inc(qed["pre_merge"])
v2_inc = inc(qed["v2"])
vonly = qed["verified_only"]

passed = [r for r in vonly if str(r.get("_verify", "")).startswith("pass")]
unverified = [r for r in vonly if not str(r.get("_verify", "")).startswith("pass")]
v2_gen = load(Path("/home/lyw/ellm_mom_20261106/rules_qed_v2_20261108/qed.json"))
failed_ids = sorted(rid_set(v2_gen) - rid_set(vonly))
rejected_gen = load(BASE / "qed.rejected.json")

hyb_ids = rid_set(hyb_inc)
new_from_vonly = sorted(hyb_ids - rid_set(bak_inc))

report["qed"] = {
    "hybrid_total": len(qed["hybrid"]),
    "hybrid_increase": len(hyb_inc),
    "hybrid_decrease": len(hyb_dec),
    "premerge_increase": len(bak_inc),
    "v2_generated_72": len(v2_gen),
    "screened_51": len(passed) + len(failed_ids),
    "passed_19": len(passed),
    "failed_rejected_32": len(failed_ids),
    "unverified_21": len(unverified),
    "verified_only_bank": len(vonly),
    "vonly_ids_in_hybrid": len(set(rid_set(vonly)) & hyb_ids),
    "new_increase_ids_from_vonly": new_from_vonly,
    "generation_rejected_bank": {
        "n": len(rejected_gen),
        "increase": sum(1 for r in rejected_gen if r.get("direction") == "increase"),
        "decrease": sum(1 for r in rejected_gen if r.get("direction") == "decrease"),
    },
    "cross_table": {
        "in_119_and_155": sorted(hyb_ids & rid_set(bak_inc)),
        "in_40_and_155": sorted(hyb_ids & rid_set(vonly)),
        "in_40_not_155": sorted(rid_set(vonly) - hyb_ids),
        "screened_pass_ids": [r["id"] for r in passed],
        "screened_fail_ids": failed_ids,
        "unverified_ids": [r["id"] for r in unverified],
    },
}

# other four properties: final bank sizes + provenance kinds
for prop in ["logp", "tpsa", "NumHAcceptors", "NumHDonors"]:
    d = load(BASE / f"{prop}.json")
    prov = d.get("provenance", {}) if isinstance(d, dict) else {}
    report[prop] = {
        "total": len(d),
        "directions": {
            "increase": sum(1 for r in d if r.get("direction") == "increase"),
            "decrease": sum(1 for r in d if r.get("direction") == "decrease"),
        },
        "provenance_kind": prov.get("kind"),
    }

(OUT / "p06_rulebank_inventory.json").write_text(
    json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
print(json.dumps({k: (v if k != "qed" else {kk: vv for kk, vv in v.items()
                   if kk != "cross_table"}) for k, v in report.items()},
                 indent=1, ensure_ascii=False)[:1500])
print("saved", OUT / "p06_rulebank_inventory.json")
