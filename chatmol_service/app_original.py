"""Original ChatMol checkpoint service (localhost:8001/run contract).

Serves the author-released ChatMol checkpoints (Ellenzzn/ChatMol, Google Drive
reference checkpoints) behind the HTTP contract consumed by utils/lc_tool.py.

  - task=describe : understanding_base.pt  (SMILES -> description)
  - task=generate : generation_noplug_base.pt (dialogue text -> SMILES list)

Loads the saved model objects directly (torch.load), so only the T5-base
tokenizer/config are fetched from Hugging Face, not the t5-base weights.
"""
import os
import re

import torch
from flask import Flask, jsonify, request
from transformers import T5Config, T5ForConditionalGeneration, T5Tokenizer

app = Flask(__name__)

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
CKPT_DIR = os.environ.get("CHATMOL_ORIGINAL_DIR", ".")
UNDERSTANDING_CKPT = os.environ.get("CHATMOL_UNDERSTANDING_CKPT", f"{CKPT_DIR}/understanding_base.pt")
GENERATION_CKPT = os.environ.get("CHATMOL_GENERATION_CKPT", f"{CKPT_DIR}/generation_noplug_base.pt")
_state = {}


def _load_model(ckpt_path):
    if ckpt_path in _state:
        return _state[ckpt_path]
    checkpoint = torch.load(ckpt_path, map_location="cpu", weights_only=False)
    if hasattr(checkpoint, "state_dict"):
        state = checkpoint.state_dict()
    elif isinstance(checkpoint, dict):
        state = checkpoint.get("state_dict") or checkpoint.get("model") or checkpoint
    else:
        raise RuntimeError(f"Unsupported checkpoint object: {type(checkpoint)}")
    if isinstance(state, dict) and state and all(k.startswith("module.") for k in state):
        state = {k[len("module."):]: v for k, v in state.items()}
    config = T5Config.from_pretrained("t5-base")
    model = T5ForConditionalGeneration(config).to(DEVICE).eval()
    model.load_state_dict(state, strict=True)
    _state[ckpt_path] = model
    return model


def _tokenizer():
    if "tokenizer" not in _state:
        _state["tokenizer"] = T5Tokenizer.from_pretrained("t5-base", model_max_length=512)
    return _state["tokenizer"]


def _extract_input_smiles(text):
    """Stateless approximation of demo.py's dialogue state.

    demo.py appends "It looks like <last_mol>." to the generation input; the
    original service kept that state across turns. Here the input molecule is
    recovered from the prompt text itself.
    """
    try:
        from rdkit import Chem
    except ImportError:
        return None
    for pattern in (r"molecule\s+(\S+)", r"\[START_I_SMILES\](.+?)\[END_I_SMILES\]"):
        for token in re.findall(pattern, text):
            if Chem.MolFromSmiles(token) is not None:
                return token
    for token in sorted(re.findall(r"[A-Za-z0-9@+\-\[\]()\\/#=.%]+", text), key=len, reverse=True):
        if Chem.MolFromSmiles(token) is not None:
            return token
    return None


def _generate(text):
    tokenizer = _tokenizer()
    model = _load_model(GENERATION_CKPT)
    if "It looks like" not in text:
        input_smiles = _extract_input_smiles(text)
        if input_smiles:
            text = f"{text} It looks like {input_smiles}. "
    tokens = tokenizer.encode(text)
    inputs = torch.tensor(tokens[-512:]).unsqueeze(0).long().to(DEVICE)
    with torch.inference_mode():
        outputs = model.generate(input_ids=inputs, max_length=128, num_beams=10, num_return_sequences=10)
    seen = set()
    candidates = []
    for out in outputs:
        decoded = tokenizer.decode(out).split("</s>")[0].strip("<pad> ").replace("<unk> ", "\\")
        for candidate in re.split(r"[\n,]+", decoded):
            candidate = candidate.strip()
            if not candidate or candidate in seen:
                continue
            seen.add(candidate)
            try:
                from rdkit import Chem
                if Chem.MolFromSmiles(candidate) is not None:
                    candidates.append(candidate)
            except Exception:
                continue
    return candidates


def _describe(smiles):
    tokenizer = _tokenizer()
    model = _load_model(UNDERSTANDING_CKPT)
    tokens = tokenizer.encode(smiles)
    inputs = torch.tensor(tokens[-512:]).unsqueeze(0).long().to(DEVICE)
    with torch.inference_mode():
        outputs = model.generate(input_ids=inputs, max_length=256, num_beams=3, num_return_sequences=1)
    return tokenizer.decode(outputs[0]).split("</s>")[0].strip("<pad> ")


@app.post("/run")
def run():
    payload = request.get_json(force=True, silent=True) or {}
    task = payload.get("task")
    text = str(payload.get("input", "")).strip()
    if not text:
        return jsonify({"result": []})
    if task == "generate":
        return jsonify({"result": _generate(text)})
    if task == "describe":
        return jsonify({"result": _describe(text)})
    return jsonify({"error": f"unknown task {task!r}", "result": []}), 400


@app.get("/health")
def health():
    return jsonify({"status": "ok", "device": DEVICE, "backend": "original_chatmol"})


if __name__ == "__main__":
    app.run(host=os.environ.get("CHATMOL_HOST", "127.0.0.1"), port=8001, threaded=False)
