# Supplementary File: Regenerated Rule Banks for RELLM

This archive contains the five molecular-editing rule banks used in
the RELLM paper ("From knowledge to rules, from retrieval to
candidates: Explainable molecular optimization with large language
models"), one JSON file per optimization property:

| File | Property | Rules | Final configuration |
|---|---|---|---|
| `logp.json` | logP | 280 | regenerated (breadth strategy) |
| `tpsa.json` | TPSA | 294 | regenerated (breadth strategy) |
| `qed.json` | QED | 293 | hybrid: breadth regeneration + bottleneck-oriented verified rules |
| `NumHAcceptors.json` | HBA count | 355 | regenerated (breadth strategy) |
| `NumHDonors.json` | HBD count | 276 | regenerated (breadth strategy) |

## Provenance

The author-original rule banks are not released with the ELLM-MOM
framework (github.com/ZianSongsbused/ELLM-MOM). All rule banks in
this archive were regenerated under the published constrained-prompt
protocol of the original framework (generation, semantic-clustering
exclusion, structural filtering, descriptor-to-SMILES mapping, semantic
completion, deduplication, family expansion). Every file carries the
provenance mark `regenerated_not_author_original` in its `provenance`
field; no component of this archive is presented as author-original
data.

For QED, the regenerated increase-direction rules showed a high rate
of directional errors under execution-based verification (32 of 51
verified rules directionally wrong). The final `qed.json` is a hybrid
bank: the breadth-regenerated ruleset augmented with a
bottleneck-oriented regeneration stage (rules conditioned on PSA / HBA /
ROTB as the dominant QED bottlenecks) followed by execution-based
directional verification, with directionally wrong increase rules
removed and decrease-direction rules retained. Details in Section 4.9
of the main manuscript and Section 1 of the supplementary materials.

## Format

Each JSON file has the structure:

```json
{
  "rules": [
    {
      "id": "R1",
      "edit_op": "+Cl@ortho",
      "smarts_trigger": ["c1ccccc1"],
      "direction": "increase",
      "rationale": "...",
      "confidence": 4
    }
  ],
  "provenance": {
    "kind": "regenerated_not_author_original",
    "merged_utc": "2026-11-08T19:42Z",
    "strategy": "..."
  }
}
```

`edit_op` is the operation string in the original framework's format;
`smarts_trigger` lists up to three RDKit-valid SMARTS patterns for the
substructure being modified; `direction` is the expected property
change direction (increase/decrease); `rationale` is the
LLM-generated explanation; `confidence` is the LLM-assigned
confidence score (4 = high).
