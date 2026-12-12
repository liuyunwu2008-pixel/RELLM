"""Audit the four wave-2 arms on identical inputs using the saved winners."""
import argparse
import csv
from collections import defaultdict
from functools import cache
from pathlib import Path

from rdkit import Chem, DataStructs, RDLogger
from rdkit.Chem import rdFingerprintGenerator
from revision_endpoint_audit import evaluate

HERE = Path(__file__).resolve().parent
ARMS = {"armA_rep2": "A", "noxr_rep2": "B", "armC_rep2": "C", "D_rep2": "D"}
FP = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048)


@cache
def fingerprint(smiles):
    return FP.GetFingerprint(Chem.MolFromSmiles(smiles))


def assess(source):
    cells = defaultdict(lambda: defaultdict(dict))
    with source.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["family"] != "rep2":
                continue
            task, mode = row["setting"].split("_")
            arm = ARMS[row["arm"]]
            mol, out = row["input"], row["winner"]
            result = cells[int(task), mode][arm]
            if mol in result:
                raise ValueError(f"Repeated input in {task} {mode} {arm}")
            passes_a = bool(out) and evaluate(mol, out, int(task), mode, "A")[0]
            if passes_a != (row["saved_success"] == "True"):
                raise ValueError("Convention A does not reproduce the archived flag")
            passes_c = bool(out) and evaluate(mol, out, int(task), mode, "C")[0]
            similar = bool(out) and DataStructs.TanimotoSimilarity(fingerprint(mol), fingerprint(out)) >= 0.4
            result[mol] = (passes_a, passes_c, passes_c and similar)
    expected = {(task, mode) for task in (202, 203, 205) for mode in ("loose", "strict")}
    if set(cells) != expected:
        raise ValueError("Unexpected task or mode coverage")
    rows = []
    for (task, mode), arms in sorted(cells.items()):
        inputs = set(arms["A"])
        if len(inputs) != 200 or set(arms) != set(ARMS.values()) or any(set(rs) != inputs for rs in arms.values()):
            raise ValueError("Expected four arms on 200 identical inputs")
        for k, criterion in enumerate(("A", "C", "C_joint")):
            successes = {a: {m for m, flags in rs.items() if flags[k]} for a, rs in arms.items()}
            a, b = successes["A"], successes["B"]
            rows.append(dict(task=task, mode=mode, criterion=criterion, n=len(inputs),
                             arm_A=len(a), arm_B=len(b), arm_C=len(successes["C"]),
                             arm_D=len(successes["D"]), both=len(a & b), A_only=len(a-b),
                             B_only=len(b-a), neither=len(inputs - (a | b)), B_minus_A_pp=(len(b)-len(a))/2))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write a reproduction of the archived CSV")
    args = parser.parse_args()
    RDLogger.DisableLog("rdApp.warning")
    rows = assess(HERE / "endpoints.csv")
    if args.output:
        with args.output.open("w", encoding="utf-8", newline="") as out:
            writer = csv.DictWriter(out, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    else:
        with (HERE / "paired_endpoint_counts.csv").open(encoding="utf-8", newline="") as stream:
            archived = list(csv.DictReader(stream))
        if archived != [{k: str(v) for k, v in row.items()} for row in rows]:
            raise ValueError("Recomputed counts differ from the archive")
        print("Verified 18 task–mode–criterion rows from 24 cells and 4,800 input records.")


if __name__ == "__main__":
    main()
