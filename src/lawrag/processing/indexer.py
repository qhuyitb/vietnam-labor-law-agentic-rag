"""Indexer: reads data/processed/chunks.jsonl, embeds with BGE-M3, upserts to Qdrant.

Produces one Qdrant collection with two named vectors per point:
  - ``dense``  : 1024-dim cosine (BGE-M3 dense)
  - ``sparse`` : SPLADE-style sparse (BGE-M3 lexical weights)

Run:
    python -m lawrag.processing.indexer [--batch-size 32] [--limit N] [--recreate]

The command is idempotent: re-running performs an upsert, not a duplicate insert.
Use ``--recreate`` to wipe the collection and start fresh.

Note on point IDs: Qdrant only accepts unsigned int or standard UUID. chunk_id in
chunks.jsonl may contain colons (e.g. "<uuid>:1"), so we derive a stable UUID via
uuid5(NAMESPACE_DNS, chunk_id).
"""

from __future__ import annotations

import argparse
import logging
import uuid
from pathlib import Path
from typing import Iterator

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    PointStruct,
    SparseIndexParams,
    SparseVector,
    SparseVectorParams,
    VectorParams,
)

from lawrag.config import get_settings
from lawrag.schemas import Chunk

log = logging.getLogger(__name__)

DENSE_DIM = 1024  # BGE-M3 dense output dimension
_UUID_NS = uuid.NAMESPACE_DNS  # namespace for deterministic UUID derivation


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _stable_uuid(chunk_id: str) -> str:
    """Derive a Qdrant-compatible UUID from any chunk_id string."""
    return str(uuid.uuid5(_UUID_NS, chunk_id))


def _iter_chunks(path: Path, limit: int | None = None) -> Iterator[Chunk]:
    with path.open(encoding="utf-8") as fh:
        for i, line in enumerate(fh):
            if limit is not None and i >= limit:
                break
            line = line.strip()
            if line:
                yield Chunk.model_validate_json(line)


def _build_payload(chunk: Chunk) -> dict:
    """Flatten chunk into a Qdrant-compatible payload dict."""
    payload = chunk.metadata.model_dump(mode="json")
    # Extra fields that live on Chunk, not ChunkMetadata
    payload["chunk_id"] = chunk.chunk_id
    payload["parent_id"] = chunk.parent_id
    payload["level"] = chunk.level
    payload["position"] = chunk.position
    payload["text"] = chunk.text
    payload["citation"] = chunk.citation
    return payload


def _ensure_collection(client: QdrantClient, name: str, *, recreate: bool) -> None:
    if recreate and client.collection_exists(name):
        client.delete_collection(name)
        log.info("Deleted existing collection %r", name)

    if not client.collection_exists(name):
        client.create_collection(
            collection_name=name,
            vectors_config={"dense": VectorParams(size=DENSE_DIM, distance=Distance.COSINE)},
            sparse_vectors_config={
                "sparse": SparseVectorParams(index=SparseIndexParams())
            },
        )
        log.info("Created collection %r (dense=%d-dim + sparse)", name, DENSE_DIM)
    else:
        log.info("Collection %r already exists, will upsert", name)


# ---------------------------------------------------------------------------
# Main logic
# ---------------------------------------------------------------------------


def index(
    batch_size: int = 32,
    limit: int | None = None,
    recreate: bool = False,
) -> None:
    settings = get_settings()

    # --- Load model ---
    from FlagEmbedding import BGEM3FlagModel  # heavy import, keep local

    use_fp16 = settings.embedding_device == "cuda"
    log.info("Loading %s on %s (fp16=%s)…", settings.embedding_model, settings.embedding_device, use_fp16)
    model = BGEM3FlagModel(
        settings.embedding_model,
        use_fp16=use_fp16,
        device=settings.embedding_device,
    )

    # --- Qdrant ---
    client = QdrantClient(url=settings.qdrant_url)
    _ensure_collection(client, settings.qdrant_collection, recreate=recreate)

    # --- Read chunks ---
    chunks_path = settings.data_dir / "processed" / "chunks.jsonl"
    chunks = list(_iter_chunks(chunks_path, limit))
    total_chunks = len(chunks)
    log.info("Loaded %d chunks from %s", total_chunks, chunks_path)

    # --- Embed and upsert in batches ---
    indexed = 0
    for batch_start in range(0, total_chunks, batch_size):
        batch = chunks[batch_start : batch_start + batch_size]
        texts = [c.embedding_text for c in batch]

        output = model.encode(
            texts,
            return_dense=True,
            return_sparse=True,
            return_colbert_vecs=False,
            batch_size=batch_size,
        )
        dense_vecs = output["dense_vecs"]          # ndarray (n, 1024)
        sparse_weights = output["lexical_weights"]  # list[dict[str, float]]

        points: list[PointStruct] = []
        for j, chunk in enumerate(batch):
            sparse = sparse_weights[j]
            points.append(
                PointStruct(
                    id=_stable_uuid(chunk.chunk_id),
                    vector={
                        "dense": dense_vecs[j].tolist(),
                        "sparse": SparseVector(
                            indices=[int(k) for k in sparse],
                            values=[float(v) for v in sparse.values()],
                        ),
                    },
                    payload=_build_payload(chunk),
                )
            )

        client.upsert(collection_name=settings.qdrant_collection, points=points)
        indexed += len(batch)

        if indexed % 500 == 0 or indexed == total_chunks:
            log.info("  indexed %d / %d", indexed, total_chunks)

    info = client.get_collection(settings.qdrant_collection)
    log.info(
        "Done. Collection %r: %d points.",
        settings.qdrant_collection,
        info.points_count,
    )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)-5s %(message)s")
    parser = argparse.ArgumentParser(
        description="Embed chunks.jsonl with BGE-M3 and upsert to Qdrant."
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=32,
        help="Chunks per encode call (default 32; lower if OOM on CPU).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        metavar="N",
        help="Only index the first N chunks (useful for smoke-testing).",
    )
    parser.add_argument(
        "--recreate",
        action="store_true",
        help="Delete and recreate the Qdrant collection before indexing.",
    )
    args = parser.parse_args()
    index(batch_size=args.batch_size, limit=args.limit, recreate=args.recreate)


if __name__ == "__main__":
    main()
