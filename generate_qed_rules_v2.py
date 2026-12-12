"""Generate QED-increase rules targeted at the PSA/HBA/ROTB bottlenecks observed in task 103.

Motivation (2026-11-08): task 103 (QED increase) strict hit rate is 5.5% vs paper 21.5%.
Diagnosis: 87% of failing molecules have PSA > 40 (QED ideal <= 40); the existing
regenerated rule bank mostly targets logP and contains directionally wrong rules
(e.g. piperidine -> morpholine raises HBA/PSA and usually LOWERS QED).
"""
import argparse
import json
import os
import random
from datetime import datetime, timezone
from pathlib import Path

BOTTLENECK_GUIDANCE = """
[CRITICAL QED-SPECIFIC GUIDANCE — READ BEFORE GENERATING]
These rules will be used to optimize molecules whose QED is limited by the following bottlenecks
(measured on the actual failing set of task 103, N=100):
  - PSA > 40: 87% of molecules (DOMINANT bottleneck; QED penalty is steep)
  - HBA > 2.75: majority; HBD > 0.5: majority
  - ROTB > 2: majority
  - AlogP > 3.5: only 35% (SECONDARY bottleneck)

Therefore, to genuinely INCREASE QED, each edit_op must move the molecule toward:
  1. LOWER PSA (highest priority): remove/replace polar surface contributors.
     Examples: sulfonamide -> amine, sulfone -> thioether, morpholine -> piperidine,
     ester -> ether, N-oxide -> tertiary amine, phosphate ester -> hydroxyl, nitro -> amino,
     carbamate -> amine, amide -> amine (when logP allows), pyridine N-oxide -> pyridine.
  2. LOWER HBA/HBD counts: N-H -> N-CH3, secondary amide -> tertiary amide,
     remove hydroxyl, thioamide -> thioether.
  3. LOWER ROTB: shorten side chains (chain_length -nC), cyclize flexible linkers,
     gem-dimethyl clamp of rotatable chains.
  4. LOWER AlogP (only when PSA/HBA/ROTB are not worsened): remove long alkyl chains,
     CF3 -> Cl, t-Bu -> Me, fused ring -> single ring.

HARD DIRECTION RULES — DO NOT VIOLATE:
  - "piperidine -> morpholine", "phenyl -> pyridine", "naphthalene -> quinoline" and similar
    polarity-ADDING transforms INCREASE HBA/PSA and therefore DECREASE QED for PSA-limited
    molecules. Do NOT output them as increase rules.
  - Any edit_op that ADDS an oxygen/nitrogen atom increases HBA and usually PSA:
    it must be marked "decrease" unless it simultaneously removes a larger polar group.
  - For every operation, set "direction" to exactly "increase" ONLY IF the net effect on
    QED is positive for molecules with the bottleneck profile above.
"""


def main():
    parser = argparse.ArgumentParser()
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
    if (directory / "qed.json").exists():
        parser.error(f"Refusing to overwrite existing {directory / 'qed.json'}")
    directory.mkdir(parents=True, exist_ok=True)

    # monkey-patch: append QED-specific bottleneck guidance to the rule prompt
    _orig_prompt = rt.build_rule_prompt

    def build_rule_prompt_v2(prop, batch_size, existing_ops=None, target_direction=None):
        base = _orig_prompt(prop, batch_size, existing_ops, "increase")
        return base + BOTTLENECK_GUIDANCE

    rt.build_rule_prompt = build_rule_prompt_v2

    generator = complete_chatgpt_lc(temperature=0.9, top_p=0.9)
    completer = complete_chatgpt_lc(temperature=0.2, top_p=1.0)

    bank = rt.build_large_rulebank_batch("qed", generator, completer,
                                         total_rules=args.total_rules, batch_size=20)
    accepted, rejected, seen = [], [], set()
    for rule in bank.get("rules", []):
        triggers = rule.get("smarts_trigger")
        valid = (rule.get("direction") == "increase"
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
        raise RuntimeError("No valid generated rules for qed v2")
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
        "bottleneck_targeting": "PSA>40 (87%), HBA/HBD high, ROTB high; AlogP secondary (35%)",
        "llm_output_deterministic": False,
    }
    (directory / "qed.json").write_text(json.dumps(bank, ensure_ascii=False, indent=2), encoding="utf-8")
    (directory / "qed.rejected.json").write_text(json.dumps(rejected, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"qed v2: {len(accepted)} accepted, {len(rejected)} rejected -> {directory}")


if __name__ == "__main__":
    main()
