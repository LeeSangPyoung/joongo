"""
RAG 지식베이스 — knowledge/*.md 를 청킹·임베딩해 FAISS 인덱스로 저장/검색.

인덱스는 1회 빌드 후 data/vectorstore 에 저장 → 매번 재임베딩 X (임베딩 사용량 제한 회피).
임베딩 모델은 config.get_embeddings() (로컬 OpenAI / 제출 AOAI, 동일 모델) 사용.
"""
from __future__ import annotations
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent))

from langchain_community.vectorstores import FAISS
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.documents import Document
from src.config import get_embeddings, KNOWLEDGE_DIR, VECTOR_DIR


def build_index():
    """knowledge/*.md 를 읽어 FAISS 인덱스 빌드 후 저장."""
    docs = []
    for md in sorted(KNOWLEDGE_DIR.glob("*.md")):
        text = md.read_text(encoding="utf-8")
        docs.append(Document(page_content=text, metadata={"source": md.name}))
    if not docs:
        raise RuntimeError(f"knowledge 문서 없음: {KNOWLEDGE_DIR}")

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=600, chunk_overlap=80,
        separators=["\n## ", "\n### ", "\n- ", "\n\n", "\n", " "],
    )
    chunks = splitter.split_documents(docs)

    emb = get_embeddings()
    vs = FAISS.from_documents(chunks, emb)
    VECTOR_DIR.mkdir(parents=True, exist_ok=True)
    vs.save_local(str(VECTOR_DIR))
    print(f"✅ 인덱스 빌드: 문서 {len(docs)}개 → 청크 {len(chunks)}개 → {VECTOR_DIR}")
    return vs


def get_retriever(k: int = 4, fetch_k: int = 20):
    """저장된 FAISS 인덱스 로드 후 retriever 반환.
    MMR(Maximal Marginal Relevance)로 유사 청크 중복을 줄이고 다양성을 확보."""
    emb = get_embeddings()
    vs = FAISS.load_local(str(VECTOR_DIR), emb, allow_dangerous_deserialization=True)
    return vs.as_retriever(
        search_type="mmr",
        search_kwargs={"k": k, "fetch_k": fetch_k, "lambda_mult": 0.5},
    )


import functools
import re

_TOKEN = re.compile(r"[0-9a-zA-Z가-힣]+")


def _lexical_rerank(query: str, texts: list[str]) -> list[str]:
    """경량 reranker — 질의 토큰과 청크의 단어 겹침 수로 재정렬(의미검색 후 정확도 보정)."""
    qset = {w for w in _TOKEN.findall((query or "").lower()) if len(w) >= 2}
    if not qset:
        return texts

    def overlap(t: str) -> int:
        low = (t or "").lower()
        return sum(1 for w in qset if w in low)

    return sorted(texts, key=overlap, reverse=True)


@functools.lru_cache(maxsize=512)
def _search_cached(query: str, k: int) -> tuple:
    # 1) MMR로 다양성 있게 넉넉히 검색(재검색) → 2) 경량 reranker로 정확도 보정 → 3) 상위 k만
    wide = max(k * 2, 6)
    docs = get_retriever(k=wide, fetch_k=max(k * 6, 24)).invoke(query)
    texts = _lexical_rerank(query, [d.page_content for d in docs])
    return tuple(texts[:k])


def search(query: str, k: int = 4) -> list[str]:
    """질의에 대한 관련 지식 청크 텍스트 반환.
    MMR 다양성 검색 → 경량 reranker 재정렬 → 상위 k (동일 질의는 LRU 캐싱)."""
    return list(_search_cached(query or "", k))


def rag_labels(hits: list[str], n: int = 3) -> list[str]:
    """인용한 RAG 청크의 짧은 라벨(첫 의미있는 줄) — 화면에 'RAG 근거'로 표시용."""
    out = []
    for h in hits:
        for line in (h or "").splitlines():
            s = line.strip().lstrip("#").strip(" -*>").strip()
            if len(s) >= 4:
                out.append(s[:48])
                break
    return out[:n]


if __name__ == "__main__":
    build_index()
    print("\n=== 검색 검증 ===")
    for q in ["맥북 에어 M2 중고 적정가", "배터리 사이클 많은 매물 상태 등급", "너무 싼 매물 사기 위험"]:
        hits = search(q, k=2)
        print(f"\nQ: {q}")
        for h in hits:
            first = h.strip().splitlines()[0]
            print("  ▸", first[:70])
