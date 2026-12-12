"""Validate each rule on an isolated molecule; success means a valid edit only."""
from rdkit import Chem


def _canonical(molecule):
    molecule = Chem.Mol(molecule)
    for atom in molecule.GetAtoms():
        atom.SetAtomMapNum(0)
    return Chem.MolToSmiles(molecule, canonical=True, isomericSmiles=True)


def execute_rules(mol_smiles, rulebank, llm, parse_operation, apply_operation):
    original = Chem.MolFromSmiles(mol_smiles)
    if original is None:
        raise ValueError("Invalid input SMILES")
    for index, atom in enumerate(original.GetAtoms(), 1):
        atom.SetAtomMapNum(index)
    source = _canonical(original)
    selected = list(rulebank.get("selected") or [])
    if not selected:
        selected = list(rulebank.get("strict") or []) + list(rulebank.get("partial") or [])
    results = []
    for item in selected:
        rule = item.get("rule") or item
        result = {"id": item.get("id"), "edit_op": rule.get("edit_op"),
                  "smarts_trigger": rule.get("smarts_trigger"), "rationale": rule.get("rationale"),
                  "new_smiles": "", "success": False}
        try:
            operation = parse_operation(result["edit_op"], result["smarts_trigger"], llm)
            candidate = apply_operation(Chem.Mol(original), operation, llm)
            if candidate is None:
                raise ValueError("Editor returned no molecule")
            Chem.SanitizeMol(candidate)
            if len(Chem.GetMolFrags(candidate)) != 1 or any(a.GetNumRadicalElectrons() or a.GetAtomicNum() == 0 for a in candidate.GetAtoms()):
                raise ValueError("Disconnected, radical or dummy-atom output")
            smiles = _canonical(candidate)
            if smiles == source:
                raise ValueError("Rule made no structural change")
            maps = [a.GetAtomMapNum() for a in candidate.GetAtoms()]
            mapped = [m for m in maps if m > 0]
            result.update(new_smiles=smiles, success=True, audit={
                "input_smiles": source, "output_smiles": smiles,
                "input_heavy_atoms": original.GetNumHeavyAtoms(), "output_heavy_atoms": candidate.GetNumHeavyAtoms(),
                "mapped_output_smiles": Chem.MolToSmiles(candidate),
                "retained_map_ids": sorted(set(mapped) & set(range(1, original.GetNumAtoms() + 1))),
                "mapping_complete": len(mapped) == len(maps) and len(set(mapped)) == len(mapped),
                "property_goal_checked": False,
            })
        except Exception as error:
            result["error"] = f"{type(error).__name__}: {error}"
        results.append(result)
    return {"property": rulebank.get("property"), "mol": mol_smiles, "selected": results}
