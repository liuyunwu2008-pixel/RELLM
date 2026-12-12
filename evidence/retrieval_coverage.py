"""Recheck strict 202/204 coverage against the archived diagnostic library."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
from rdkit import Chem, DataStructs, RDLogger
from rdkit.Chem import Crippen, rdFingerprintGenerator, rdMolDescriptors

ROOT = Path(__file__).resolve().parent
GEN = rdFingerprintGenerator.GetMorganGenerator(radius=2)


def describe(smiles):
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        raise ValueError("Unparseable archived molecule")
    aromatic = Crippen.MolLogP(mol)
    fp = GEN.GetSparseCountFingerprint(mol)
    kek = Chem.MolFromSmiles(smiles)
    Chem.Kekulize(kek, clearAromaticFlags=False)
    return (fp, (aromatic, Crippen.MolLogP(kek)),
            (rdMolDescriptors.CalcNumHBA(mol), rdMolDescriptors.CalcNumHBD(mol)),
            (rdMolDescriptors.CalcNumHBA(kek), rdMolDescriptors.CalcNumHBD(kek)))


def audit():
    data = json.loads((ROOT / "input_db_lists.json").read_text(encoding="utf-8-sig"))
    library = data["retrieval_db_10k"]
    if len(library) != 10000 or len(set(library)) != 10000:
        raise ValueError("Expected 10,000 distinct library strings")
    refs = [describe(s) for s in library]
    fps = [v[0] for v in refs]
    logp = np.array([v[1] for v in refs])
    counts = np.array([[v[2],v[3]] for v in refs])
    result = []
    for task, prop in [(202,0),(204,1)]:
        inputs = sorted(data["inputs_by_task"][str(task)])
        if len(inputs) != 200 or len(set(inputs)) != 200 or set(inputs).intersection(library):
            raise ValueError("Unexpected inputs or exact input/library overlap")
        for inp in inputs:
            fp, input_logp, aromatic_counts, kek_counts = describe(inp)
            sim = np.array(DataStructs.BulkTanimotoSimilarity(fp, fps))
            row = {"task": task, "input": inp}
            for convention, input_form, output_form in [("A",1,0),("B",1,1),("C",0,0)]:
                target = (aromatic_counts,kek_counts)[input_form][prop]
                eligible = ((logp[:,output_form]-input_logp[input_form] > 0.5)
                            & (counts[:,output_form,prop]-target > 1) & (sim > 0))
                row[convention] = int(np.any(eligible))
            result.append(row)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path)
    args = parser.parse_args()
    RDLogger.DisableLog("rdApp.warning")
    rows = audit()
    if args.output:
        with args.output.open("w",encoding="utf-8",newline="") as stream:
            writer = csv.DictWriter(stream,fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    else:
        with (ROOT / "retrieval_coverage.csv").open(encoding="utf-8",newline="") as stream:
            if list(csv.DictReader(stream)) != [{k:str(v) for k,v in r.items()} for r in rows]:
                raise ValueError("Archived input-level coverage differs from recomputation")
    for task in (202,204):
        print(task, {c:sum(r[c] for r in rows if r["task"] == task) for c in "ABC"})


if __name__ == "__main__":
    main()
