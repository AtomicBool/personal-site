"""Qwen3 embedding backend built on transformers.

This module is import-safe without torch: the heavy imports happen inside
functions, so `build.py` can import it under a Python that has no ML stack and
fall back to `tools/embed_worker.py` in the conda env instead.

Pooling follows the Qwen3-Embedding model card: last non-padding token,
then L2 normalization. Documents (blog summaries) get no instruction prefix.
"""
from __future__ import annotations

# Import torch before numpy: on Intel XPU builds, importing numpy first can make
# the XPU runtime report zero devices (torch 2.14 + oneAPI in this env).
try:
    import torch  # noqa: F401
except ImportError:
    pass

import numpy as np

_MODEL_CACHE: dict[tuple[str, str], tuple[object, object]] = {}


def resolve_device(preference: str = "auto"):
    """Use torch.accelerator for the current device; CPU when there is none."""
    import torch

    preference = (preference or "auto").strip()
    if preference and preference != "auto":
        return torch.device(preference)

    accelerator = getattr(torch, "accelerator", None)
    if accelerator is not None:
        device = accelerator.current_accelerator(check_available=True)
        if device is not None:
            return device
    return torch.device("cpu")


def device_label(device) -> str:
    """`xpu:0` / `cuda:0` / `cpu` — current index comes from torch.accelerator."""
    import torch

    if getattr(device, "type", "cpu") != "cpu":
        accelerator = getattr(torch, "accelerator", None)
        if accelerator is not None and accelerator.is_available():
            try:
                return f"{device.type}:{accelerator.current_device_index()}"
            except Exception:  # noqa: BLE001 - label only
                pass
    return str(device)


def _load_model(model_name: str, device):
    import torch
    from transformers import AutoModel, AutoTokenizer

    key = (model_name, str(device))
    if key in _MODEL_CACHE:
        return _MODEL_CACHE[key]

    print(f"[embed] loading {model_name} on {device_label(device)} ...", flush=True)
    tokenizer = AutoTokenizer.from_pretrained(model_name, trust_remote_code=True)
    tokenizer.padding_side = "left"
    model = AutoModel.from_pretrained(model_name, trust_remote_code=True)
    model.to(device)
    model.eval()
    _MODEL_CACHE[key] = (tokenizer, model)
    return tokenizer, model


def embed_texts(
    texts: list[str],
    model_name: str,
    device_preference: str = "auto",
    batch_size: int = 8,
    max_length: int = 2048,
) -> tuple[np.ndarray, str]:
    """Return an (n, dim) float32 array of L2-normalized embeddings."""
    import torch
    import torch.nn.functional as F

    if not texts:
        return np.zeros((0, 0), dtype=np.float32), "cpu"

    device = resolve_device(device_preference)
    tokenizer, model = _load_model(model_name, device)
    batch_size = max(1, int(batch_size))
    vectors: list[np.ndarray] = []

    for start in range(0, len(texts), batch_size):
        batch = texts[start:start + batch_size]
        encoded = tokenizer(
            batch,
            padding=True,
            truncation=True,
            max_length=max_length,
            return_tensors="pt",
        )
        encoded = {key: value.to(device) for key, value in encoded.items()}

        with torch.inference_mode():
            hidden = model(**encoded).last_hidden_state

        mask = encoded["attention_mask"]
        left_padding = bool((mask[:, -1].sum() == mask.shape[0]).item())
        if left_padding:
            pooled = hidden[:, -1]
        else:
            lengths = mask.sum(dim=1) - 1
            pooled = hidden[torch.arange(hidden.size(0), device=hidden.device), lengths]

        pooled = F.normalize(pooled, p=2, dim=1)
        vectors.append(pooled.float().cpu().numpy())

    return np.vstack(vectors).astype(np.float32), device_label(device)
