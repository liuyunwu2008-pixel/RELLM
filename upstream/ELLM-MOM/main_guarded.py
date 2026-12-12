"""CPU editor entry point using the frozen public ELLM-MOM fragment resources.

This is an alternative experimental backend, not the original LLM pipeline.
"""
import sys
from pathlib import Path

experiment = Path(__file__).resolve().parents[2] / "quick_experiment"
if not (experiment / "optimize_molecule_v3.py").is_file():
    raise SystemExit("Deploy quick_experiment next to upstream/ELLM-MOM first")
sys.path.insert(0, str(experiment))
from optimize_molecule_v3 import main

if __name__ == "__main__":
    main()
