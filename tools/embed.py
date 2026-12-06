#!/usr/bin/env python3
"""Turn blog `summary` fields into 2D cloud coordinates.

Reads content/blog/{lang}/*.md, keeps posts that have a non-empty `summary`
(a commented-out summary counts as absent), embeds the summaries, reduces them
to 2D with PCA, normalizes to [-1, 1] and writes data/cloud-{lang}.json.

Providers:
    sentence-transformers   real semantic embeddings (default with --provider auto)
    hash                    dependency-free character/word hashing, for previewing
                            the cloud interaction without downloading a model

Examples:
    python tools/embed.py --provider sentence-transformers \
        --model Qwen/Qwen3-Embedding-0.6B
    python tools/embed.py --provider hash          # quick preview

If sentence-transformers is not installed, `--provider auto` falls back to hash.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parent.parent
FM_RE = re.compile(r"^---[ \t]*\n(.*?)\n---[ \t]*\n?", re.S)


def read_languages() -> list[str]:
    path = ROOT / "site.yml"
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return list((data.get("site") or {}).get("languages") or [])


def read_summaries(lang: str) -> list[dict]:
    folder = ROOT / "content" / "blog" / lang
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


def hash_embeddings(texts: list[str], dim: int = 1024) -> np.ndarray:
    """Deterministic, dependency-free embedding: hashed char n-grams + words."""
    vectors = np.zeros((len(texts), dim), dtype=np.float64)
    for row, text in enumerate(texts):
        compact = re.sub(r"\s+", "", text.lower())
        for n in (2, 3):
            for i in range(max(0, len(compact) - n + 1)):
                gram = compact[i:i + n]
                digest = hashlib.blake2b(gram.encode("utf-8"), digest_size=8).digest()
                index = int.from_bytes(digest[:4], "little") % dim
                sign = 1.0 if digest[4] & 1 else -1.0
                vectors[row, index] += sign
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            digest = hashlib.blake2b(word.encode("utf-8"), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "little") % dim
            vectors[row, index] += 2.0 if not (digest[4] & 1) else -2.0
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return vectors / norms


def st_embeddings(texts: list[str], model_name: str) -> np.ndarray:
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise SystemExit(
            "sentence-transformers is not installed.\n"
            "  pip install sentence-transformers\n"
            "or preview with: python tools/embed.py --provider hash"
        ) from exc

    print(f"Loading {model_name} ...")
    model = SentenceTransformer(model_name, trust_remote_code=True)
    vectors = model.encode(
        texts,
        batch_size=8,
        show_progress_bar=True,
        convert_to_numpy=True,
        normalize_embeddings=True,
    )
    return np.asarray(vectors, dtype=np.float64)


def project_2d(vectors: np.ndarray) -> np.ndarray:
    count = len(vectors)
    if count == 0:
        return np.zeros((0, 2))
    if count == 1:
        return np.zeros((1, 2))
    if count == 2:
        return np.array([[-1.0, 0.0], [1.0, 0.0]])

    from sklearn.decomposition import PCA
    return PCA(n_components=2, random_state=0).fit_transform(vectors)


def normalize_points(coords: np.ndarray, margin: float = 0.92) -> np.ndarray:
    coords = np.asarray(coords, dtype=float)
    if len(coords) == 0:
        return coords
    coords = coords - coords.mean(axis=0)
    span = float(np.max(np.abs(coords)))
    if span <= 1e-12:
        # Identical summaries: lay the points on a ring so they stay visible.
        angles = np.linspace(0, 2 * np.pi, len(coords), endpoint=False)
        coords = np.column_stack([np.cos(angles), np.sin(angles)])
        if len(coords) == 1:
            return np.zeros((1, 2))
        span = 1.0
    return coords / span * margin


def build_language(lang: str, provider: str, model_name: str,
                   out_dir: Path) -> None:
    rows = read_summaries(lang)
    if not rows:
        print(f"[{lang}] no posts with a summary — skipped")
        return
    if len(rows) < 3:
        print(f"[{lang}] only {len(rows)} summary post(s); "
              f"the cloud will look sparse")

    texts = [row["summary"] for row in rows]
    chosen = provider
    if provider == "auto":
        try:
            import sentence_transformers  # noqa: F401
            chosen = "sentence-transformers"
        except ImportError:
            chosen = "hash"
            print(f"[{lang}] sentence-transformers not installed; using hash preview")

    if chosen == "sentence-transformers":
        vectors = st_embeddings(texts, model_name)
    elif chosen == "hash":
        vectors = hash_embeddings(texts)
    else:
        raise SystemExit(f"unknown provider: {chosen}")

    coords = normalize_points(project_2d(vectors))
    points = [
        {
            "slug": row["slug"],
            "x": round(float(coords[i, 0]), 4),
            "y": round(float(coords[i, 1]), 4),
        }
        for i, row in enumerate(rows)
    ]

    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"cloud-{lang}.json"
    payload = {
        "provider": chosen,
        "model": model_name if chosen == "sentence-transformers" else "hash-char-ngram",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "points": points,
    }
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                        encoding="utf-8")
    print(f"[{lang}] {len(points)} point(s) -> {out_path.relative_to(ROOT)}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Embed blog summaries and project them to 2D"
    )
    parser.add_argument("--provider", choices=["auto", "hash", "sentence-transformers"],
                        default="auto")
    parser.add_argument("--model", default="Qwen/Qwen3-Embedding-0.6B")
    parser.add_argument("--lang", action="append", choices=read_languages() or None,
                        help="language to process (repeatable; default: all)")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "data")
    args = parser.parse_args()

    langs = args.lang or read_languages()
    if not langs:
        raise SystemExit("no languages found in site.yml")
    for lang in langs:
        build_language(lang, args.provider, args.model, args.out_dir)

    print("Now run: python build.py")


if __name__ == "__main__":
    main()
