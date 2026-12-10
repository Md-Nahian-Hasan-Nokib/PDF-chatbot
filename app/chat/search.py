"""Step 3: store the chunks in FAISS and find the best ones for a question.

We run two searches and merge them:
  * meaning: bge-small embeddings in FAISS, finds "big data" for "very large datasets";
  * words:   BM25, finds exact terms and numbers such as "DBSCAN", "AUC" or "0.45".

Run `python -m app.search` to build the index, or `python -m app.search "question"`
to see which chunks a question finds.
"""
import hashlib
import json
import logging
import re
import sys

import faiss
import numpy as np
from fastembed import TextEmbedding
from rank_bm25 import BM25Okapi

from app import config
from app.chunker import Chunk, make_chunks
from app.extract import extract

log = logging.getLogger("pdfbot")

# bge models are trained with this sentence in front of questions (not in front of documents).
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
LABEL = re.compile(r"\b(figure|fig\.?|table)\s*([\dA]\.\d\.\d)\b", re.I)
STOP_WORDS = set("a an and are as at be by do does for from how in is it of on or that the this to was what which with".split())


def tokenize(text):
    """Lower-case words and numbers, with a plural 's' removed so that scale = scales."""
    words = re.findall(r"[a-z]+|\d+(?:\.\d+)*", text.lower().replace("ï", "i").replace("²", "2"))
    return [w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in words if w not in STOP_WORDS]


class SearchIndex:
    def __init__(self, chunks, vectors, embedder):
        self.chunks = chunks
        self.embedder = embedder
        self.faiss = faiss.IndexFlatIP(vectors.shape[1])  # inner product of unit vectors = cosine
        self.faiss.add(vectors)
        self.bm25 = BM25Okapi([tokenize(c.search_text()) for c in chunks])

    def search(self, question, top_k=None):
        top_k = top_k or config.TOP_K
        query = np.array(list(self.embedder.embed([QUERY_PREFIX + question])), dtype="float32")
        _, by_meaning = self.faiss.search(query, 30)
        by_words = np.argsort(-self.bm25.get_scores(tokenize(question)), kind="stable")[:30]

        # Reciprocal rank fusion: a chunk scores 1 / (60 + rank) in each list. It uses only
        # the ranks, so the two very different score scales never have to be compared.
        scores = {}
        for ranking in (by_meaning[0], by_words):
            for rank, chunk_id in enumerate(ranking):
                scores[int(chunk_id)] = scores.get(int(chunk_id), 0) + 1 / (60 + rank)

        # If the question names "Table 3.5.1", that table must be in the result.
        named = {f"{'Table' if m[0].lower() == 'table' else 'Figure'} {m[1].upper()}" for m in LABEL.findall(question)}
        for chunk in self.chunks:
            if chunk.label and chunk.label in named:
                scores[chunk.id] = scores.get(chunk.id, 0) + 1

        best = sorted(scores, key=scores.get, reverse=True)[:top_k]
        return [self.chunks[i] for i in best]


def _fingerprint():
    """Changes when the book, the figure texts, the code or the settings change."""
    digest = hashlib.sha256(f"{config.MAX_CHUNK_WORDS}|{config.EMBEDDING_MODEL}".encode())
    code = [config.ROOT / "app" / name for name in ("extract.py", "chunker.py")]
    for path in [config.PDF_PATH, config.FIGURES_PATH, *code]:
        digest.update(path.read_bytes() if path.exists() else b"missing")
    return digest.hexdigest()


def load_index():
    """Load the saved index, or build it when it is missing or out of date."""
    embedder = TextEmbedding(config.EMBEDDING_MODEL)
    chunk_file, vector_file = config.INDEX_DIR / "chunks.json", config.INDEX_DIR / "vectors.faiss"
    fingerprint = _fingerprint()

    if chunk_file.exists() and vector_file.exists():
        saved = json.loads(chunk_file.read_text(encoding="utf-8"))
        if saved["fingerprint"] == fingerprint:
            stored = faiss.read_index(str(vector_file))
            return SearchIndex([Chunk(**c) for c in saved["chunks"]], stored.reconstruct_n(0, stored.ntotal), embedder)

    log.info("Building the search index from %s", config.PDF_PATH.name)
    chunks = make_chunks(extract(config.PDF_PATH))
    index = build_index(chunks, embedder)
    config.INDEX_DIR.mkdir(exist_ok=True)
    faiss.write_index(index.faiss, str(vector_file))
    saved = {"fingerprint": fingerprint, "chunks": [c.to_dict() for c in chunks]}
    chunk_file.write_text(json.dumps(saved, ensure_ascii=False, indent=1), encoding="utf-8")
    return index


def build_index(chunks, embedder):
    vectors = np.array(list(embedder.embed([c.search_text() for c in chunks])), dtype="float32")
    faiss.normalize_L2(vectors)
    return SearchIndex(chunks, vectors, embedder)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    index = load_index()
    print(f"{len(index.chunks)} chunks in the index")
    if len(sys.argv) > 1:
        for chunk in index.search(" ".join(sys.argv[1:])):
            print(f"\n--- {chunk.type} | {chunk.section} | page {chunk.page} {chunk.label}\n{chunk.text[:300]}")
