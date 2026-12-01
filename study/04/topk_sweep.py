from __future__ import annotations

import csv
import os
from pathlib import Path

from sentence_transformers import SentenceTransformer

from embedding_lab import cosine_similarity, validate_embedding_batch
from main import (
    DEFAULT_DOCUMENT_PATH,
    DEFAULT_EMBED_MODEL,
    Chunk,
    chunk_text,
    embed_texts,
    load_env_file,
    load_markdown,
)


BASE_DIR = Path(__file__).resolve().parent
DISTRACTORS = [
    "会员积分在订单完成后发放，具体有效期以积分规则为准。",
    "纸质发票和电子发票具有同等效力，可在订单页申请。",
    "普通地区预计三个工作日内发货，偏远地区时效另行计算。",
    "电子产品保修期以保修卡和有效购买凭证为准。",
    "优惠券退回规则取决于活动类型和订单取消时间。",
    "账号密码可通过绑定手机号验证后重置。",
    "大型家电安装需要提前预约，可用时间以安装服务页面为准。",
    "账号注销后的个人信息处理方式以隐私政策为准。",
]
CASES = [
    (
        "Q1",
        "普通商品签收后多少天内可以无理由退货？",
        ("七天内", "商品完好"),
    ),
    (
        "Q2",
        "商品有质量问题时，寄回运费由谁承担？",
        ("寄回运费由商家承担",),
    ),
    (
        "Q3",
        "定制商品和生鲜商品支持七天无理由退货吗？",
        ("消费者定作", "鲜活易腐"),
    ),
    (
        "Q4",
        "申请退货需要哪些条件，运费由谁承担？",
        (
            "商品完好",
            "寄回运费由商家承担",
            "寄回运费由消费者承担",
        ),
    ),
    ("Q5", "会员可以延长到十五天退货吗？", ()),
]


def main() -> None:
    load_env_file(BASE_DIR.parent / ".env")
    model = os.getenv("RAG_EMBED_MODEL") or DEFAULT_EMBED_MODEL
    embedder = SentenceTransformer(model)
    text = load_markdown(DEFAULT_DOCUMENT_PATH)
    chunks = chunk_text(text)
    chunks.extend(
        Chunk(f"D{index:02d}", content, -1, -1)
        for index, content in enumerate(DISTRACTORS, start=1)
    )
    if len(chunks) < 10:
        raise RuntimeError(
            f"TopK 1..10 requires at least 10 chunks, got {len(chunks)}"
        )

    document_vectors = embed_texts(
        embedder,
        [chunk.content for chunk in chunks],
    )
    dimension = validate_embedding_batch(
        document_vectors,
        expected_count=len(chunks),
    )
    query_vectors = embed_texts(
        embedder,
        [question for _, question, _ in CASES],
    )
    validate_embedding_batch(
        query_vectors,
        expected_count=len(CASES),
        expected_dimension=dimension,
    )

    rows: list[dict[str, object]] = []
    for (case_id, question, markers), query_vector in zip(
        CASES,
        query_vectors,
        strict=True,
    ):
        ranked = sorted(
            zip(chunks, document_vectors, strict=True),
            key=lambda item: cosine_similarity(query_vector, item[1]),
            reverse=True,
        )
        top_score = cosine_similarity(query_vector, ranked[0][1])
        marker_ranks = [
            next(
                (
                    rank
                    for rank, (chunk, _) in enumerate(ranked, start=1)
                    if marker in chunk.content
                ),
                None,
            )
            for marker in markers
        ]
        if any(rank is None for rank in marker_ranks):
            raise RuntimeError(
                f"evidence marker missing after chunking: {case_id}"
            )
        numeric_ranks = [
            rank for rank in marker_ranks if rank is not None
        ]
        first_evidence_rank = min(numeric_ranks, default=None)
        full_evidence_k = max(numeric_ranks, default=None)
        for top_k in range(1, 11):
            selected = ranked[:top_k]
            context = "\n".join(chunk.content for chunk, _ in selected)
            covered = sum(marker in context for marker in markers)
            evidence_recall = (
                covered / len(markers) if markers else None
            )
            noise_chunks = sum(
                not any(marker in chunk.content for marker in markers)
                for chunk, _ in selected
            )
            rows.append(
                {
                    "case_id": case_id,
                    "question": question,
                    "top_k": top_k,
                    "evidence_recall": evidence_recall,
                    "noise_chunks": noise_chunks,
                    "context_chars": len(context),
                    "top_score": top_score,
                    "first_evidence_rank": first_evidence_rank,
                    "full_evidence_k": full_evidence_k,
                    "selected_ids": "|".join(
                        chunk.chunk_id for chunk, _ in selected
                    ),
                }
            )

    path = BASE_DIR / "reports" / "topk-sweep.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"saved: {path}")


if __name__ == "__main__":
    main()
