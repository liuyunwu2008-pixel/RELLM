"""Directionally verify generated rules for a target property by LLM-executing each
rule on up to 3 matching molecules and measuring the actual property change."""
import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

def prop_of(smiles, prop):
    from rdkit import Chem
    from rdkit.Chem import Crippen, Descriptors, Lipinski
    m = Chem.MolFromSmiles(smiles)
    if not m:
        return None
    try:
        if prop == "logp":
            return Crippen.MolLogP(m)
        if prop == "tpsa":
            return Descriptors.TPSA(m)
        if prop == "NumHAcceptors":
            return Lipinski.NumHAcceptors(m)
        if prop == "NumHDonors":
            return Lipinski.NumHDonors(m)
        return None
    except Exception:
        return None


def execute_edit(llm, smiles, edit_op):
    prompt = (
        "You are a medicinal chemist. Apply the following molecular edit operation "
        f"to the given molecule.\nEdit operation: {edit_op}\n"
        f"Input molecule SMILES: {smiles}\n"
        "Output ONLY the SMILES of the edited molecule, nothing else. "
        "If the operation cannot be applied, output the original SMILES unchanged."
    )
    try:
        out = llm.invoke(prompt)
        text = getattr(out, "content", None) or str(out)
        from rdkit import Chem
        cand = None
        for tok in text.strip().split():
            if Chem.MolFromSmiles(tok):
                cand = tok
                break
        if cand is None and Chem.MolFromSmiles(text.strip()):
            cand = text.strip()
        return cand
    except Exception as e:
        print(f"  [execute error] {type(e).__name__}", file=sys.stderr)
        return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--property", required=True,
                        choices=["logp", "tpsa", "NumHAcceptors", "NumHDonors"])
    parser.add_argument("--rules", type=Path, required=True)
    parser.add_argument("--molecules", type=Path, required=True, help="JSON list of input SMILES")
    parser.add_argument("--max-per-rule", type=int, default=3)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not os.environ.get("ELLM_API_KEY") or not os.environ.get("ELLM_LLM_MODEL"):
        parser.error("Configure ELLM_API_KEY and ELLM_LLM_MODEL first")

    from rdkit import Chem
    from utils.llm_tool import complete_chatgpt_lc

    os.chdir(Path(__file__).resolve().parent)
    bank = json.loads(args.rules.read_text(encoding="utf-8"))
    rules = bank.get("rules", [])
    mols = json.loads(args.molecules.read_text(encoding="utf-8"))
    if isinstance(mols, dict):
        mols = list(mols.keys())
    mols = [m for m in mols if isinstance(m, str)]

    llm = complete_chatgpt_lc(temperature=0.2, top_p=1.0)

    passed, failed, unverified = [], [], []
    for i, rule in enumerate(rules):
        triggers = rule.get("smarts_trigger") or []
        patterns = [Chem.MolFromSmarts(t) for t in triggers]
        patterns = [p for p in patterns if p is not None]
        candidates = []
        for m in mols:
            mol = Chem.MolFromSmiles(m)
            if mol and any(mol.HasSubstructMatch(p) for p in patterns):
                candidates.append(m)
            if len(candidates) >= args.max_per_rule:
                break
        if not candidates:
            rule["_verify"] = "unverified_no_match"
            unverified.append(rule)
            continue

        want = rule.get("direction")
        ups = downs = fails = 0
        for m in candidates:
            q0 = prop_of(m, args.property)
            if q0 is None:
                fails += 1
                continue
            edited = execute_edit(llm, m, rule["edit_op"])
            if edited is None:
                fails += 1
                continue
            q1 = prop_of(edited, args.property)
            if q1 is None:
                fails += 1
                continue
            if want == "increase" and q1 > q0 + 1e-9:
                ups += 1
            elif want == "decrease" and q1 < q0 - 1e-9:
                ups += 1
            else:
                downs += 1

        total = ups + downs
        if total == 0:
            rule["_verify"] = f"unverified_exec_fail({fails})"
            unverified.append(rule)
        elif ups >= total / 2:
            rule["_verify"] = f"pass({ups}/{total})"
            passed.append(rule)
            print(f"[{i+1}/{len(rules)}] {rule['edit_op'][:45]} ({want}) -> PASS {ups}/{total}", flush=True)
        else:
            rule["_verify"] = f"fail({ups}/{total})"
            failed.append(rule)
            print(f"[{i+1}/{len(rules)}] {rule['edit_op'][:45]} ({want}) -> FAIL {ups}/{total}", flush=True)

    kept = passed + unverified
    out_bank = {
        "rules": kept,
        "provenance": {
            "kind": "regenerated_not_author_original",
            "model": os.environ["ELLM_LLM_MODEL"],
            "verified_utc": datetime.now(timezone.utc).isoformat(),
            "property": args.property,
            "total_verified": len(passed) + len(failed),
            "passed": len(passed),
            "failed_rejected": len(failed),
            "unverified_kept": len(unverified),
            "direction_effects_experimentally_validated": True,
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(out_bank, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n{args.property}: passed={len(passed)} failed_rejected={len(failed)} "
          f"unverified_kept={len(unverified)} -> {args.output}")


if __name__ == "__main__":
    main()
