#!/usr/bin/env python3
"""Subprocess worker: embed texts with a Python that has torch + transformers.

`build.py` calls this automatically when the current interpreter has no ML
stack but a conda env (e.g. `transformer`) does. It can also be run by hand.

Input JSON:
    {"model": "...", "device": "auto", "batch_size": 8,
     "max_length": 2048, "texts": ["...", "..."]}

Output JSON:
    {"model": "...", "device": "xpu:0", "count": 3,
     "vectors": [[...], [...], [...]]}
"""
from __future__ import annotations

import argparse
import json
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools.embed_backend import embed_texts  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    payload = json.loads(args.input.read_text(encoding="utf-8"))
    texts = [str(text) for text in payload.get("texts") or []]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if not texts:
        args.output.write_text(json.dumps({"vectors": [], "count": 0}),
                               encoding="utf-8")
        return

    vectors, device = embed_texts(
        texts,
        model_name=str(payload.get("model") or "Qwen/Qwen3-Embedding-0.6B"),
        device_preference=str(payload.get("device") or "auto"),
        batch_size=int(payload.get("batch_size") or 8),
        max_length=int(payload.get("max_length") or 2048),
    )
    result = {
        "model": payload.get("model"),
        "device": device,
        "count": int(vectors.shape[0]),
        "vectors": [[round(float(x), 6) for x in row] for row in vectors.tolist()],
    }
    args.output.write_text(json.dumps(result), encoding="utf-8")
    print(f"[embed] {result['count']} vector(s) on {device}", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001 - surface the real traceback to the caller
        traceback.print_exc()
        sys.exit(1)
