"""Generate direction-verified editing rules for a target property, with
bottleneck-aware guidance. Generalized from the QED v2 pipeline (2026-11-08)."""
import argparse
import json
import os
import random
from datetime import datetime, timezone
from pathlib import Path

PROPERTY_GUIDANCE = {
    "logp": """
[CRITICAL logp-SPECIFIC GUIDANCE]
For "decrease" rules (lower logP / higher water solubility): remove or shorten alkyl chains
(chain_length -nC), replace phenyl with pyridine/pyrimidine, add polar substituents (OH, NH2,
COOH, morpholine), CF3 -> Cl/F, t-Bu -> Me, ester -> amide.
For "increase" rules (raise logP): add halogens (Cl, Br, F), add alkyl chains, add phenyl/fused
rings, replace polar groups with apolar ones (amide -> ester, OH -> OMe).
HARD RULES: an edit_op must move logP in the declared direction for the majority of contexts;
do NOT declare "+OH@para" as increase. Set "direction" accordingly.
""",
    "tpsa": """
[CRITICAL tpsa-SPECIFIC GUIDANCE]
For "decrease" rules (lower TPSA): remove polar surface contributors - sulfonamide -> amine,
sulfone -> thioether, morpholine -> piperidine, ester -> ether, carbamate -> amine,
N-oxide -> amine, remove hydroxyl, amide -> amine (when logP allows), pyridine -> benzene.
For "increase" rules (raise TPSA): add OH/NH2/COOH/sulfonamide/phosphate, benzene -> pyridine,
ether -> ester, amine -> amide.
HARD RULES: any edit_op that ADDS an oxygen or nitrogen raises TPSA (increase);
any edit_op that REMOVES a heteroatom lowers TPSA (decrease). Do NOT violate this.
""",
    "NumHAcceptors": """
[CRITICAL NumHAcceptors-SPECIFIC GUIDANCE]
HBA = N or O atoms (basic form). "increase" rules: add N/O-containing groups (OH, NH2, OMe,
pyridine, morpholine, amide, sulfonamide), benzene -> pyridine, CH2 -> O or NH in rings/chains.
"decrease" rules: remove N/O groups (OH -> H, OMe -> Me, morpholine -> piperidine,
amide -> ester/ketone, pyridine -> benzene, NH -> CH2).
HARD RULES: direction must match the net change in N+O count; do NOT declare
"piperidine -> morpholine" as decrease.
""",
    "NumHDonors": """
[CRITICAL NumHDonors-SPECIFIC GUIDANCE]
HBD = NH/OH groups. "increase" rules: add OH/NH/NH2 groups, ester -> amide,
tertiary amine -> primary/secondary amine, OMe -> OH.
"decrease" rules: remove OH/NH (OH -> H or OMe, NH -> N-CH3, primary amide -> tertiary amide,
NH2 -> NMe2, phenol -> anisole).
HARD RULES: direction must match the net change in NH+OH count; do NOT declare
"N-CH3 -> NH" as decrease.
""",
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--property", required=True,
                        choices=["logp", "tpsa", "NumHAcceptors", "NumHDonors"])
    parser.add_argument("--total-rules", type=int, default=150)
    parser.add_argument("--seed", type=int, default=20261108)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not os.environ.get("ELLM_API_KEY") or not os.environ.get("ELLM_LLM_MODEL"):
        parser.error("Configure ELLM_API_KEY and ELLM_LLM_MODEL in the process environment first")
    from rdkit import Chem
    from utils.llm_tool import complete_chatgpt_lc
    import utils.rulebook_tool as rt

    random.seed(args.seed)
    os.chdir(Path(__file__).resolve().parent)
    directory = args.output.resolve()
    if (directory / f"{args.property}.json").exists():
        parser.error(f"Refusing to overwrite existing {directory / f'{args.property}.json'}")
    directory.mkdir(parents=True, exist_ok=True)

    _orig_prompt = rt.build_rule_prompt

    def build_rule_prompt_v2(prop, batch_size, existing_ops=None, target_direction=None):
        base = _orig_prompt(prop, batch_size, existing_ops, target_direction)
        return base + PROPERTY_GUIDANCE[prop]

    rt.build_rule_prompt = build_rule_prompt_v2

    generator = complete_chatgpt_lc(temperature=0.9, top_p=0.9)
    completer = complete_chatgpt_lc(temperature=0.2, top_p=1.0)

    bank = rt.build_large_rulebank_batch(args.property, generator, completer,
                                         total_rules=args.total_rules, batch_size=20)
    accepted, rejected, seen = [], [], set()
    for rule in bank.get("rules", []):
        triggers = rule.get("smarts_trigger")
        valid = (rule.get("direction") in ("increase", "decrease")
                 and isinstance(rule.get("edit_op"), str) and bool(rule["edit_op"].strip())
                 and isinstance(triggers, list)
                 and all(isinstance(s, str) and Chem.MolFromSmarts(s) is not None for s in triggers))
        key = (rule["edit_op"], tuple(sorted(triggers))) if valid else None
        if not valid or key in seen:
            rejected.append(rule)
            continue
        seen.add(key)
        accepted.append(rule)
    if not accepted:
        raise RuntimeError(f"No valid generated rules for {args.property} v2")
    bank["rules"] = accepted
    bank["provenance"] = {
        "kind": "regenerated_not_author_original",
        "model": os.environ["ELLM_LLM_MODEL"],
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "python_random_seed": args.seed,
        "requested_rules": args.total_rules,
        "accepted_rules": len(accepted),
        "schema_rejected": len(rejected),
        "direction_effects_experimentally_validated": False,
        "bottleneck_targeting": args.property,
        "llm_output_deterministic": False,
    }
    (directory / f"{args.property}.json").write_text(json.dumps(bank, ensure_ascii=False, indent=2), encoding="utf-8")
    (directory / f"{args.property}.rejected.json").write_text(json.dumps(rejected, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{args.property} v2: {len(accepted)} accepted, {len(rejected)} rejected -> {directory}")


if __name__ == "__main__":
    main()
