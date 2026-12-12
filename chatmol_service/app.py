"""MolT5-based rebuild of the ChatMol service endpoint (localhost:8001/run).

Reimplementation boundary: the original ChatMol weights and training code were
not published with the ELLM-MOM repository. This service reproduces the HTTP
contract consumed by utils/lc_tool.py using public MolT5 checkpoints:

  - task=describe : molt5-large-cap2mol (SMILES -> caption)
  - task=generate : molt5-large-caption2smiles (dialogue text -> SMILES list)

Weights and behaviour differ from the original ChatMol service; results using
this endpoint must be labelled as a rebuilt service, not the original.
"""
import os
import re

import torch
from flask import Flask, jsonify, request
from rdkit import Chem
from transformers import AutoTokenizer, T5ForConditionalGeneration

app = Flask(__name__)

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
MODEL_ROOT = os.environ.get("CHATMOL_MODEL_ROOT", "models")
DESCRIBE_MODEL = os.environ.get("CHATMOL_DESCRIBE_MODEL", f"{MODEL_ROOT}/molt5-large-smiles2caption")
GENERATE_MODEL = os.environ.get("CHATMOL_GENERATE_MODEL", f"{MODEL_ROOT}/molt5-large-caption2smiles")
MAX_LENGTH = 512
_cache = {}


def load_model(path):
    if path not in _cache:
        tokenizer = AutoTokenizer.from_pretrained(path, model_max_length=MAX_LENGTH)
        model = T5ForConditionalGeneration.from_pretrained(path).to(DEVICE).eval()
        _cache[path] = (tokenizer, model)
    return _cache[path]


def is_valid_smiles(text):
    try:
        return Chem.MolFromSmiles(text) is not None
    except Exception:
        return False


def _parse_generated(text):
    seen, smiles = set(), []
    for candidate in re.split(r"[\n,;]+", text):
        candidate = candidate.strip()
        if not candidate or candidate in seen:
            continue
        seen.add(candidate)
        if is_valid_smiles(candidate):
            smiles.append(candidate)
    return smiles


@app.post("/run")
def run():
    payload = request.get_json(force=True, silent=True) or {}
    task = payload.get("task")
    text = str(payload.get("input", "")).strip()
    if not text:
        return jsonify({"result": []})
    if task == "generate":
        tokenizer, model = load_model(GENERATE_MODEL)
        inputs = tokenizer(text, return_tensors="pt", truncation=True, max_length=MAX_LENGTH).to(DEVICE)
        with torch.inference_mode():
            outputs = model.generate(**inputs, max_length=MAX_LENGTH, num_beams=5, num_return_sequences=5)
        decoded = [tokenizer.decode(out, skip_special_tokens=True) for out in outputs]
        return jsonify({"result": [s for d in decoded for s in _parse_generated(d)]})
    if task == "describe":
        tokenizer, model = load_model(DESCRIBE_MODEL)
        inputs = tokenizer(text, return_tensors="pt", truncation=True, max_length=MAX_LENGTH).to(DEVICE)
        with torch.inference_mode():
            outputs = model.generate(**inputs, max_length=MAX_LENGTH, num_beams=3)
        return jsonify({"result": tokenizer.decode(outputs[0], skip_special_tokens=True)})
    return jsonify({"error": f"unknown task {task!r}", "result": []}), 400


@app.get("/health")
def health():
    return jsonify({"status": "ok", "device": DEVICE})


if __name__ == "__main__":
    app.run(host=os.environ.get("CHATMOL_HOST", "127.0.0.1"), port=8001, threaded=False)
