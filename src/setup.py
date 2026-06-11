"""
셋업/갱신 — 한 번에: ① 매물 수집(캐시) ② RAG 인덱스 ③ 이미지 해시(사진도용).
최초 셋업 또는 데이터 갱신 시: python -m src.setup
(RAG '판단 규칙'은 정적, '시세'는 매물 캐시(동적)에서 옴 — 이 스크립트로 캐시·인덱스 갱신)
"""
import sys, pathlib, json
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from src.tools.collectors import collect_all
from src.rag.store import build_index as build_rag
from src.agents.image_dup import build_index as build_img
from src.config import DATA_DIR

QUERIES = ["맥북 에어", "맥북 프로"]   # 수집 품목 (노트북/전자기기 확장 시 여기 추가)


def main():
    print("① 매물 수집 (번개/당근/중고나라)...")
    data = collect_all(QUERIES)
    (DATA_DIR / "listings_cache.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"   → {len(data)}건 저장")

    print("② RAG 인덱스 빌드 (knowledge/*.md → FAISS)...")
    build_rag()

    print("③ 이미지 해시 (사진 도용/중복 탐지)...")
    build_img()

    print("\n✅ 셋업/갱신 완료 — 이제 uvicorn / streamlit 실행")


if __name__ == "__main__":
    main()
