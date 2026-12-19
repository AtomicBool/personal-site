#!/usr/bin/env python3
"""Embedding cache + 2D PCA for the blog point cloud.

The build calls `ensure_embeddings()` automatically. Embeddings are cached by
the SHA-256 of the summary text, so editing one post only recomputes that one.
There is one shared cache per project/user (independent of which content
folder `-c` points at); it is a single float32 .npz file holding one section
per (provider, model), so different content folders / models never clobber
each other:

    tmp/embedding-cache.npz
    meta         JSON: {"version": 2, "sections": [{provider, model, dim}, ...]}
    hashes_<i>   "<sha256(summary)>" keys for section i
    vectors_<i>  float32 array of shape (n, dim) for section i

Embedding runs with transformers on the accelerator reported by
`torch.accelerator.current_accelerator()`. If the current Python has no torch,
this module finds a conda env (e.g. `transformer`) and calls
`tools/embed_worker.py` as a subprocess. If no such env exists and the provider
is `auto`, it falls back to a dependency-free hash preview.

The CLI is optional (build does this itself); it is useful for prewarming and
for inspecting the resulting 2D coordinates:

    python tools/embed.py
    python tools/embed.py --provider hash   # separate preview cache
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.tmpdir import project_tempdir, tmp_env  # noqa: E402
CONTENT = ROOT / "content"
FM_RE = re.compile(r"^---[ \t]*\n(.*?)\n---[ \t]*\n?", re.S)
DEFAULT_MODEL = "Qwen/Qwen3-Embedding-0.6B"
HASH_PROVIDER = "hash"
HASH_MODEL = "hash-char-ngram"
DEFAULT_CACHE = "tmp/embedding-cache.npz"
HASH_CACHE = str(ROOT / "tmp" / "embedding-cache-hash.npz")
CACHE_VERSION = 2

_PYTHON_SEARCHED = False
_EMBED_PYTHON: str | None = None


# ---------------------------------------------------------------------------
# reading posts
# ---------------------------------------------------------------------------
def read_languages() -> list[str]:
    path = CONTENT / "site.yml"
    if not path.exists():
        return []
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return list((data.get("site") or {}).get("languages") or [])


def read_embed_config() -> dict:
    path = CONTENT / "site.yml"
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    cloud = ((data.get("blog") or {}).get("cloud") or {})
    return dict(cloud.get("embed") or {})


def read_summaries(lang: str) -> list[dict]:
    folder = CONTENT / "blog" / lang
    rows: list[dict] = []
    if not folder.exists():
        return rows
    for path in sorted(folder.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        match = FM_RE.match(text)
        if not match:
            continue
        meta = yaml.safe_load(match.group(1)) or {}
        if not isinstance(meta, dict) or meta.get("draft"):
            continue
        summary = str(meta.get("summary") or "").strip()
        if not summary:
            continue
        rows.append({
            "slug": path.stem,
            "title": str(meta.get("title") or path.stem),
            "summary": summary,
        })
    return rows


# ---------------------------------------------------------------------------
# embeddings
# ---------------------------------------------------------------------------
def summary_hash(text: str) -> str:
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()


def hash_embeddings(texts: list[str], dim: int = 1024) -> list[list[float]]:
    """Dependency-free preview embedding: hashed char n-grams + words."""
    rows: list[list[float]] = []
    for text in texts:
        vector = [0.0] * dim
        compact = "".join(text.lower().split())
        for n in (2, 3):
            for i in range(max(0, len(compact) - n + 1)):
                gram = compact[i:i + n]
                digest = hashlib.blake2b(gram.encode("utf-8"), digest_size=8).digest()
                index = int.from_bytes(digest[:4], "little") % dim
                vector[index] += 1.0 if digest[4] & 1 else -1.0
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            digest = hashlib.blake2b(word.encode("utf-8"), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "little") % dim
            vector[index] += 2.0 if not (digest[4] & 1) else -2.0
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        rows.append([value / norm for value in vector])
    return rows


def _ml_in_process() -> bool:
    try:
        return (importlib.util.find_spec("torch") is not None
                and importlib.util.find_spec("transformers") is not None)
    except (ImportError, ValueError):
        return False


def _can_import_ml(python: str) -> bool:
    try:
        result = subprocess.run(
            [python, "-c", "import torch, transformers"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=300,
            check=False,
        )
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _python_candidates(explicit: str | None):
    if explicit:
        yield explicit
    env = os.environ.get("EMBED_PYTHON")
    if env:
        yield env

    base = Path(sys.prefix)
    envs = base / "envs"
    if envs.exists():
        for name in ("transformer", "transformers"):
            for path in (envs / name / "python.exe", envs / name / "bin" / "python"):
                if path.exists():
                    yield str(path)
        for env_dir in sorted(envs.iterdir()):
            for path in (env_dir / "python.exe", env_dir / "bin" / "python"):
                if path.exists():
                    yield str(path)

    for name in ("python3", "python"):
        found = shutil.which(name)
        if found:
            yield found


def find_embed_python(explicit: str | None = None) -> str | None:
    """Find a Python that can `import torch, transformers` (cached per process)."""
    global _PYTHON_SEARCHED, _EMBED_PYTHON
    if _PYTHON_SEARCHED and not explicit:
        return _EMBED_PYTHON
    if explicit:
        if Path(explicit).exists() and _can_import_ml(explicit):
            return explicit
        return None

    seen: set[str] = set()
    for candidate in _python_candidates(None):
        path = str(Path(candidate))
        if path in seen:
            continue
        seen.add(path)
        if Path(path).resolve() == Path(sys.executable).resolve():
            continue
        if _can_import_ml(path):
            _EMBED_PYTHON = path
            _PYTHON_SEARCHED = True
            print(f"[embed] using ML Python: {path}", flush=True)
            return path
    _PYTHON_SEARCHED = True
    _EMBED_PYTHON = None
    return None


def _transformers_ready(explicit_python: str | None) -> bool:
    if _ml_in_process():
        return True
    return find_embed_python(explicit_python) is not None


def _embed_with_worker(texts, cfg, python_path):
    python = find_embed_python(python_path)
    if not python:
        raise RuntimeError(
            "no Python with torch + transformers found. Set "
            "blog.cloud.embed.python in content/site.yml (or EMBED_PYTHON), "
            "or use provider: hash."
        )
    with project_tempdir(prefix="personal-site-embed-") as tmp:
        input_path = Path(tmp) / "input.json"
        output_path = Path(tmp) / "output.json"
        payload = {
            "model": cfg["model"],
            "device": cfg["device"],
            "batch_size": cfg["batch_size"],
            "max_length": cfg["max_length"],
            "texts": texts,
        }
        input_path.write_text(json.dumps(payload, ensure_ascii=False),
                              encoding="utf-8")
        print(f"[embed] {len(texts)} new embedding(s) via {python}", flush=True)
        result = subprocess.run(
            [python, str(ROOT / "tools" / "embed_worker.py"),
             str(input_path), str(output_path)],
            cwd=str(ROOT),
            check=False,
            env=tmp_env(),
        )
        if result.returncode != 0 or not output_path.exists():
            raise RuntimeError("embedding worker failed; see the traceback above")
        data = json.loads(output_path.read_text(encoding="utf-8"))
    return data["vectors"], str(data.get("device") or "?")


def _embed_with_transformers(texts, cfg, python_path):
    if _ml_in_process():
        from tools.embed_backend import embed_texts
        return embed_texts(
            texts,
            model_name=cfg["model"],
            device_preference=cfg["device"],
            batch_size=cfg["batch_size"],
            max_length=cfg["max_length"],
        )
    return _embed_with_worker(texts, cfg, python_path)


# ---------------------------------------------------------------------------
# cache
# ---------------------------------------------------------------------------
def _resolve_path(value, default: str) -> Path:
    path = Path(value or default)
    return path if path.is_absolute() else ROOT / path


def _empty_cache() -> dict:
    # sections: (provider, model) -> {"provider", "model", "pairs": {hash: np.ndarray}}
    return {"sections": {}}


def _load_cache(path: Path) -> dict:
    if not path.exists():
        return _empty_cache()
    try:
        with np.load(path, allow_pickle=False) as data:
            if "meta" not in data.files:
                raise ValueError("missing meta")
            meta = json.loads(str(data["meta"].item()))
            sections: dict = {}
            for index, item in enumerate(meta.get("sections") or []):
                provider = str(item.get("provider") or "")
                model = str(item.get("model") or "")
                if not provider or not model:
                    continue
                hashes = data[f"hashes_{index}"].tolist()
                vectors = data[f"vectors_{index}"]
                pairs = {
                    str(key): np.asarray(vector, dtype=np.float32)
                    for key, vector in zip(hashes, vectors)
                }
                if pairs:
                    sections[(provider, model)] = {
                        "provider": provider,
                        "model": model,
                        "pairs": pairs,
                    }
    except (OSError, ValueError, KeyError, TypeError, EOFError,
            zipfile.BadZipFile) as exc:
        print(f"[embed] cannot read cache {path}: {exc}; starting fresh",
              flush=True)
        return _empty_cache()
    return {"sections": sections}


def _save_cache(path: Path, sections: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    arrays: dict = {}
    meta_sections: list[dict] = []
    for (provider, model), section in sections.items():
        hashes: list[str] = []
        vectors: list[np.ndarray] = []
        dim: int | None = None
        for key, value in (section.get("pairs") or {}).items():
            vec = np.asarray(value, dtype=np.float32).reshape(-1)
            if vec.size == 0:
                continue
            if dim is None:
                dim = int(vec.size)
            elif vec.size != dim:
                continue
            hashes.append(str(key))
            vectors.append(vec)
        if not hashes:
            continue
        index = len(meta_sections)
        meta_sections.append({
            "provider": str(provider),
            "model": str(model),
            "dim": dim,
        })
        arrays[f"hashes_{index}"] = np.asarray(hashes, dtype=str)
        arrays[f"vectors_{index}"] = np.stack(vectors)
    arrays["meta"] = np.asarray(json.dumps(
        {"version": CACHE_VERSION, "sections": meta_sections},
        ensure_ascii=False,
    ))
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as fh:
        np.savez(fh, **arrays)
    tmp.replace(path)


def _cache_dim(pairs: dict) -> int | None:
    for value in pairs.values():
        if len(value):
            return len(value)
    return None


def ensure_embeddings(
    texts: list[str],
    embed_cfg: dict | None = None,
    *,
    provider_override: str | None = None,
    cache_override: str | Path | None = None,
) -> tuple[list[list[float]], dict]:
    """Return (n, dim) vectors, reading/writing the summary-hash cache."""
    cfg = dict(embed_cfg or {})
    texts = [str(text).strip() for text in texts]
    requested = str(provider_override or cfg.get("provider") or "auto").lower()
    if requested not in ("auto", "transformers", HASH_PROVIDER):
        raise ValueError(f"unknown embedding provider: {requested}")

    model = str(cfg.get("model") or DEFAULT_MODEL)
    device = str(cfg.get("device") or "auto")
    python_path = str(cfg.get("python") or "").strip() or None
    batch_size = int(cfg.get("batch_size") or 8)
    max_length = int(cfg.get("max_length") or 2048)
    cache_path = _resolve_path(cache_override or cfg.get("cache"), DEFAULT_CACHE)
    sections = _load_cache(cache_path)["sections"]

    # Pick the provider. `auto` trusts an existing matching section so a cache
    # hit needs neither torch nor a subprocess. Sections of other providers
    # or models in the same cache file are left untouched.
    transformer_section = sections.get(("transformers", model))
    hash_section = sections.get((HASH_PROVIDER, HASH_MODEL))
    if requested == HASH_PROVIDER:
        provider = HASH_PROVIDER
    elif requested == "transformers":
        provider = "transformers"
    elif transformer_section and transformer_section["pairs"]:
        provider = "transformers"
    elif hash_section and hash_section["pairs"]:
        # `auto` upgrades a hash preview cache once a real backend exists.
        if _transformers_ready(python_path):
            provider = "transformers"
        else:
            provider = HASH_PROVIDER
    elif _transformers_ready(python_path):
        provider = "transformers"
    else:
        provider = HASH_PROVIDER
        print("[embed] no torch/transformers found; using hash preview",
              flush=True)

    if provider == HASH_PROVIDER:
        model = HASH_MODEL
    existing = sections.get((provider, model))
    pairs = dict(existing["pairs"]) if existing else {}

    if not texts:
        return [], {
            "provider": provider,
            "model": model,
            "hits": 0,
            "computed": 0,
            "device": "cache",
            "cache": str(cache_path),
        }

    keys = [summary_hash(text) for text in texts]
    dim = _cache_dim(pairs)
    missing: list[int] = []
    for i, key in enumerate(keys):
        value = pairs.get(key)
        if value is None or not len(value) or (
            dim is not None and len(value) != dim
        ):
            missing.append(i)

    hits = len(texts) - len(missing)
    computed = len(missing)
    device_used = "cache"

    if missing:
        need = [texts[i] for i in missing]
        run_cfg = {
            "model": model,
            "device": device,
            "batch_size": batch_size,
            "max_length": max_length,
        }
        if provider == HASH_PROVIDER:
            new_vectors = hash_embeddings(need)
            device_used = "hash"
        else:
            new_vectors, device_used = _embed_with_transformers(
                need, run_cfg, python_path
            )

        if len(new_vectors) != len(missing):
            raise RuntimeError(
                f"embedding backend returned {len(new_vectors)} vectors "
                f"for {len(missing)} texts"
            )
        for index, vector in zip(missing, new_vectors):
            pairs[keys[index]] = np.asarray(
                [round(float(value), 6) for value in vector], dtype=np.float32
            )
        sections[(provider, model)] = {
            "provider": provider,
            "model": model,
            "pairs": pairs,
        }
        _save_cache(cache_path, sections)
        print(f"[embed] cache {cache_path}: {hits} hit, {computed} new",
              flush=True)

    matrix = [[float(value) for value in pairs[key]] for key in keys]
    return matrix, {
        "provider": provider,
        "model": model,
        "hits": hits,
        "computed": computed,
        "device": device_used,
        "cache": str(cache_path),
    }


# ---------------------------------------------------------------------------
# 2D projection
# ---------------------------------------------------------------------------
def project_points(vectors, margin: float = 0.92) -> list[list[float]]:
    """PCA to 2D, then center and scale into [-margin, margin].

    Deliberately pure Python: the transformer conda env's numpy/sklearn LAPACK
    build crashes on this Windows machine, and the number of posts is tiny.
    """
    rows = [[float(value) for value in row] for row in vectors]
    count = len(rows)
    if count == 0:
        return []
    if count == 1:
        return [[0.0, 0.0]]
    if count == 2:
        return [[-margin, 0.0], [margin, 0.0]]

    dim = len(rows[0])
    if dim == 0:
        return _ring(count, margin)

    means = [sum(row[j] for row in rows) / count for j in range(dim)]
    centered = [[row[j] - means[j] for j in range(dim)] for row in rows]

    def dot(a, b):
        return sum(x * y for x, y in zip(a, b))

    def norm(a):
        return math.sqrt(max(0.0, dot(a, a)))

    def orthogonalize(v, basis):
        for u in basis:
            projection = dot(v, u)
            v = [x - projection * y for x, y in zip(v, u)]
        return v

    # Gram matrix: eigenvectors of Xc Xc^T are the PCA sample scores.
    gram = [[0.0] * count for _ in range(count)]
    for i in range(count):
        for j in range(i, count):
            value = dot(centered[i], centered[j])
            gram[i][j] = value
            gram[j][i] = value

    def matvec(v):
        return [dot(row, v) for row in gram]

    def power(basis, iterations: int = 200):
        v = [1.0 + ((i * 7 + 3) % 13) / 10.0 for i in range(count)]
        v = orthogonalize(v, basis)
        length = norm(v)
        if length < 1e-12:
            return None, 0.0
        v = [x / length for x in v]
        for _ in range(iterations):
            w = orthogonalize(matvec(v), basis)
            length = norm(w)
            if length < 1e-12:
                return None, 0.0
            w = [x / length for x in w]
            converged = dot(w, v) > 1.0 - 1e-13
            v = w
            if converged:
                break
        return v, max(0.0, dot(v, matvec(v)))

    first, first_value = power([])
    second, second_value = (None, 0.0)
    if first is not None:
        second, second_value = power([first])
    if first is None or first_value <= 1e-12:
        return _ring(count, margin)

    first_scale = math.sqrt(first_value)
    second_scale = math.sqrt(second_value) if second is not None else 0.0
    coords = [
        [first[i] * first_scale,
         second[i] * second_scale if second is not None else 0.0]
        for i in range(count)
    ]

    mean_x = sum(x for x, _ in coords) / count
    mean_y = sum(y for _, y in coords) / count
    coords = [[x - mean_x, y - mean_y] for x, y in coords]
    span = max(
        max(abs(x) for x, _ in coords),
        max(abs(y) for _, y in coords),
    )
    if span <= 1e-12:
        return _ring(count, margin)
    factor = margin / span
    return [[x * factor, y * factor] for x, y in coords]


def _ring(count: int, margin: float) -> list[list[float]]:
    angles = [2 * math.pi * i / count for i in range(count)]
    return [[math.cos(angle) * margin, math.sin(angle) * margin]
            for angle in angles]


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(
        description="Warm the blog embedding cache and print 2D coordinates"
    )
    parser.add_argument("--provider", choices=["auto", "hash", "transformers"],
                        default=None)
    parser.add_argument("--model", default=None)
    parser.add_argument("--device", default=None)
    parser.add_argument("--python", default=None,
                        help="Python with torch+transformers (default: auto)")
    parser.add_argument("--cache", default=None)
    parser.add_argument("--batch-size", type=int, default=None)
    parser.add_argument("--max-length", type=int, default=None)
    parser.add_argument("--lang", action="append", choices=read_languages() or None,
                        help="language to process (repeatable; default: all)")
    args = parser.parse_args()

    cfg = read_embed_config()
    if args.provider:
        cfg["provider"] = args.provider
    if args.model:
        cfg["model"] = args.model
    if args.device:
        cfg["device"] = args.device
    if args.python:
        cfg["python"] = args.python
    if args.cache:
        cfg["cache"] = args.cache
    elif args.provider == "hash":
        cfg["cache"] = HASH_CACHE
    if args.batch_size:
        cfg["batch_size"] = args.batch_size
    if args.max_length:
        cfg["max_length"] = args.max_length

    langs = args.lang or read_languages()
    if not langs:
        raise SystemExit("no languages found in content/site.yml")

    groups = [(lang, read_summaries(lang)) for lang in langs]
    texts = [row["summary"] for _, rows in groups for row in rows]
    if not texts:
        print("no posts with a summary")
        return

    vectors, info = ensure_embeddings(texts, cfg)
    print(f"provider={info['provider']} model={info['model']} "
          f"hits={info['hits']} new={info['computed']} device={info['device']}")
    print(f"cache={info['cache']}")

    offset = 0
    for lang, rows in groups:
        count = len(rows)
        coords = project_points(vectors[offset:offset + count])
        offset += count
        print(f"[{lang}] {count} post(s)")
        for row, (x, y) in zip(rows, coords):
            print(f"  {row['slug']}: ({x:+.3f}, {y:+.3f})")


if __name__ == "__main__":
    main()
