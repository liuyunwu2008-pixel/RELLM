"""Recheck the shared endpoint records with the study's archived evaluator."""
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from rdkit import RDLogger, rdBase
from revision_endpoint_audit import evaluate, props


def main():
    root = Path(__file__).resolve().parent
    summary = json.loads((root / "endpoint_audit.json").read_text(encoding="utf-8"))
    checker = root / "revision_endpoint_audit.py"
    if hashlib.sha256(checker.read_bytes()).hexdigest() != summary["script_sha256"]:
        raise ValueError("Evaluator differs from the archived version")
    if rdBase.rdkitVersion != summary["rdkit_version"]:
        raise ValueError(f"Expected RDKit {summary['rdkit_version']}, found {rdBase.rdkitVersion}")
    RDLogger.DisableLog("rdApp.warning")
    inputs = defaultdict(set)
    hits = Counter()
    offsets = defaultdict(list)
    sensitivity = defaultdict(Counter)
    with (root / "endpoints.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            family, setting, arm = row["family"], row["setting"], row["arm"]
            key = "/".join(filter(None, (family, setting, arm)))
            input_smiles, winner = row["input"], row["winner"]
            if input_smiles in inputs[key]:
                raise ValueError(f"Duplicate input in {key}")
            inputs[key].add(input_smiles)
            task, mode = setting.split("_")
            task = int(task)
            focus = (task in (202, 204) and mode == "strict"
                     and (family == "main" or (family == "rep2" and arm == "D_rep2")))
            if focus:
                offsets[key].append(props(input_smiles)["logp"] - props(input_smiles, True)["logp"])
            if bool(winner) != (row["saved_success"] == "True"):
                raise ValueError(f"Winner and saved success disagree in {key}")
            if winner:
                ok, _ = evaluate(input_smiles, winner, task, mode, row["convention"])
                if not ok:
                    raise ValueError(f"Endpoint failed in {key}: {input_smiles}")
                hits[key] += 1
                if focus:
                    for convention in "ABC":
                        passed, _ = evaluate(input_smiles, winner, task, mode, convention)
                        sensitivity[key][convention] += int(passed)
    if set(inputs) != set(summary["cells"]) or len(inputs) != 80:
        raise ValueError("Unexpected cell list")
    for key, cell in summary["cells"].items():
        if len(inputs[key]) != 200 or hits[key] != cell["success"]:
            raise ValueError(f"Cell counts differ in {key}")
    for task in (202, 203, 205):
        for mode in ("loose", "strict"):
            keys = [f"rep2/{task}_{mode}/{arm}" for arm in
                    ("armA_rep2", "noxr_rep2", "armC_rep2", "D_rep2")]
            if any(inputs[key] != inputs[keys[0]] for key in keys):
                raise ValueError(f"Input-set difference across arms on {task} {mode}")
    print(f"{len(inputs)} cells, {sum(map(len, inputs.values()))} records, {sum(hits.values())} confirmed successes")
    for key in sorted(offsets):
        delta = offsets[key]
        print(key, dict(sensitivity[key]), "median self logP offset", round(median(delta), 6),
              "self logP offset > 0.5", sum(x > 0.5 for x in delta))


if __name__ == "__main__":
    main()
