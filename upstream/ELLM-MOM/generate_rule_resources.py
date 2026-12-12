"""Regenerate explicitly labelled rule resources with a configured LLM backend."""
import argparse
import json
import os
import random
import time
from datetime import datetime, timezone
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--properties", nargs="+", choices=["logp", "tpsa", "qed", "NumHAcceptors", "NumHDonors"], default=["logp", "tpsa"])
    parser.add_argument("--total-rules", type=int, default=300)
    parser.add_argument("--seed", type=int, default=20261106)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not os.environ.get("ELLM_API_KEY") or not os.environ.get("ELLM_LLM_MODEL"):
        parser.error("Configure ELLM_API_KEY and ELLM_LLM_MODEL in the process environment first")
    if args.total_rules < 1:
        parser.error("total-rules must be positive")
    directory = args.output.resolve()
    if any((directory / f"{prop}.json").exists() for prop in args.properties):
        parser.error("Refusing to overwrite existing rule banks")
    from rdkit import Chem
    from utils.llm_tool import complete_chatgpt_lc
    from utils.rulebook_tool import build_large_rulebank_batch
    random.seed(args.seed)
    os.chdir(Path(__file__).resolve().parent)
    directory.mkdir(parents=True, exist_ok=True)
    generator = complete_chatgpt_lc(temperature=0.9, top_p=0.9)
    completer = complete_chatgpt_lc(temperature=0.2, top_p=1.0)
    for prop in args.properties:
        # 本地适配：LLM 返回畸形 JSON 会导致整批失败；按属性级重试
        # （温度采样使每次重试得到不同输出），避免一个坏批次杀死整个生成。
        bank = None
        for attempt in range(1, 6):
            try:
                bank = build_large_rulebank_batch(prop, generator, completer, total_rules=args.total_rules, batch_size=20)
                break
            except Exception as error:
                print(f"{prop}: batch attempt {attempt} failed: {type(error).__name__}: {error}", flush=True)
                if attempt == 5:
                    raise
                time.sleep(5)
        accepted, rejected, seen = [], [], set()
        for rule in bank.get("rules", []):
            triggers = rule.get("smarts_trigger")
            valid = isinstance(rule.get("edit_op"), str) and bool(rule["edit_op"].strip()) and rule.get("direction") in ["increase", "decrease"]
            valid = valid and isinstance(triggers, list) and all(isinstance(s, str) and Chem.MolFromSmarts(s) is not None for s in triggers)
            key = (rule["edit_op"], tuple(sorted(triggers))) if valid else None
            if not valid or key in seen:
                rejected.append(rule)
                continue
            seen.add(key)
            accepted.append(rule)
        if not accepted:
            raise RuntimeError(f"No valid generated rules for {prop}")
        bank["rules"] = accepted
        bank["provenance"] = {"kind": "regenerated_not_author_original", "model": os.environ["ELLM_LLM_MODEL"],
                              "created_utc": datetime.now(timezone.utc).isoformat(), "python_random_seed": args.seed,
                              "requested_rules": args.total_rules, "accepted_rules": len(accepted), "schema_rejected": len(rejected),
                              "direction_effects_experimentally_validated": False, "llm_output_deterministic": False}
        (directory / f"{prop}.json").write_text(json.dumps(bank, ensure_ascii=False, indent=2), encoding="utf-8")
        (directory / f"{prop}.rejected.json").write_text(json.dumps(rejected, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"{prop}: {len(accepted)} accepted, {len(rejected)} rejected; regenerated resource")


if __name__ == "__main__":
    main()
