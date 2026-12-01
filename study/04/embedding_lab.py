from __future__ import annotations

import json
import os
from math import sqrt
from pathlib import Path

from sentence_transformers import SentenceTransformer

from main import DEFAULT_EMBED_MODEL, embed_texts, load_env_file


BASE_DIR = Path(__file__).resolve().parent
PAIRS = [
    (
        "semantic_similar",
        "商品有质量问题，退货运费由商家承担",
        "货物存在瑕疵，寄回快递费由卖方支付",
    ),
    (
        "opposite_meaning",
        "定制商品支持七天无理由退货",
        "定制商品不支持七天无理由退货",
    ),
    (
        "ambiguous_keyword",
        "苹果手机出现质量问题如何退货",
        "苹果水果腐烂后如何申请退款",
    ),
]


def require_same_dimension(a: list[float], b: list[float]) -> None:
    if not a or not b:
        raise ValueError("vectors must not be empty")
    if len(a) != len(b):
        raise ValueError(
            f"dimension mismatch: left={len(a)} right={len(b)}"
        )


def vector_norm(vector: list[float]) -> float:
    if not vector:
        raise ValueError("vector must not be empty")
    return sqrt(sum(value * value for value in vector))


def dot_product(a: list[float], b: list[float]) -> float:
    require_same_dimension(a, b)
    return sum(left * right for left, right in zip(a, b))


def cosine_similarity(a: list[float], b: list[float]) -> float:
    denominator = vector_norm(a) * vector_norm(b)
    if denominator == 0:
        raise ValueError("zero vector has no cosine similarity")
    return dot_product(a, b) / denominator


def l2_distance(a: list[float], b: list[float]) -> float:
    require_same_dimension(a, b)
    return sqrt(
        sum((left - right) ** 2 for left, right in zip(a, b))
    )


def validate_embedding_batch(
    vectors: list[list[float]],
    *,
    expected_count: int,
    expected_dimension: int | None = None,
) -> int:
    if len(vectors) != expected_count:
        raise ValueError(
            f"embedding count mismatch: "
            f"expected={expected_count} actual={len(vectors)}"
        )
    if not vectors or any(not vector for vector in vectors):
        raise ValueError("embedding vectors must not be empty")

    dimensions = {len(vector) for vector in vectors}
    if len(dimensions) != 1:
        raise ValueError(f"inconsistent dimensions: {dimensions}")
    dimension = dimensions.pop()
    if expected_dimension is not None and dimension != expected_dimension:
        raise ValueError(
            f"index dimension mismatch: "
            f"expected={expected_dimension} actual={dimension}"
        )
    if any(vector_norm(vector) == 0 for vector in vectors):
        raise ValueError("zero embedding vector is not allowed")
    return dimension


def main() -> None:
    # Keep the embedding configuration identical to main.py: DeepSeek handles
    # chat generation there, while the local BGE model creates embeddings.
    load_env_file(BASE_DIR.parent / ".env")
    model = os.getenv("RAG_EMBED_MODEL") or DEFAULT_EMBED_MODEL
    embedder = SentenceTransformer(model)
    texts = list(
        dict.fromkeys(
            text
            for _, left, right in PAIRS
            for text in (left, right)
        )
    )
    vectors = embed_texts(embedder, texts)
    dimension = validate_embedding_batch(
        vectors,
        expected_count=len(texts),
    )
    by_text = dict(zip(texts, vectors, strict=True))

    results: list[dict[str, object]] = []
    for name, left, right in PAIRS:
        a = by_text[left]
        b = by_text[right]
        row = {
            "name": name,
            "left": left,
            "right": right,
            "left_norm": vector_norm(a),
            "right_norm": vector_norm(b),
            "cosine": cosine_similarity(a, b),
            "dot_product": dot_product(a, b),
            "l2_distance": l2_distance(a, b),
        }
        results.append(row)
        print(json.dumps(row, ensure_ascii=False, indent=2))

    report = {
        "embedding_model": model,
        "embedding_backend": "sentence-transformers",
        "dimension": dimension,
        "pairs": results,
    }
    path = BASE_DIR / "reports" / "embedding-pairs.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"saved: {path}")


if __name__ == "__main__":
    main()
