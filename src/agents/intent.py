"""
의도 파싱 — 자연어 요청에서 검색 조건(키워드/가격/등급) 추출 (Prompt Eng + Structured Output).
예: "깨끗한 맥북 에어 m2 100만원 이하" → {keywords:'맥북 에어 m2', max_price:1000000, min_grade:'A'}
"검색을 누르면 자연어 → 조건 자동 변환" UX의 핵심.
"""
from __future__ import annotations
import re, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent))

from pydantic import BaseModel, Field
from src.config import get_llm


def _extract_price(text: str) -> int:
    """가격 상한을 정규식으로 확정 추출 (LLM 불안정 보완). '300만'→3000000, '1,500,000'→1500000."""
    t = (text or "").replace(",", "")
    m = re.search(r"(\d+)\s*만", t)               # '300만', '90만원'
    if m:
        return int(m.group(1)) * 10000
    m = re.search(r"(\d{6,})\s*원", t) or re.search(r"\b(\d{6,})\b", t)  # '1500000원'
    if m:
        return int(m.group(1))
    return 0


def _extract_grade(text: str) -> str:
    """상태등급을 정규식으로 확정 추출. 'A급'→A, '미개봉'→S, '깨끗'→A."""
    t = text or ""
    if re.search(r"미개봉|미사용|새\s*제품|새것|풀박", t):
        return "S"
    m = re.search(r"([SABCsabc])\s*급", t)
    if m:
        return m.group(1).upper()
    if re.search(r"깨끗|클린|민트|상급|상태\s*좋", t):
        return "A"
    return ""


class Intent(BaseModel):
    keywords: str = Field(description="검색 핵심어 — 모델/브랜드/스펙/출시연도만. 가격·등급·'이하'·'찾아줘'·플랫폼명·'깨끗한' 같은 형용사는 제외. 출시연도(2024/2025 등)는 유지. 예: '맥북 에어 m2', '2025 그램 16', 'asus tuf a14'")
    max_price: int = Field(description="최대 가격(원 단위 정수). '100만원'→1000000, '90만'→900000. 명시 없으면 0")
    min_grade: str = Field(description="최소 상태등급 'S'|'A'|'B'|'C'. '미개봉/새것'→S, '깨끗한/A급'→A, 보통→B, 명시 없으면 'C'")


def parse_request(text: str) -> dict:
    """자연어 → {keywords, max_price, min_grade}. 실패 시 원문을 키워드로 폴백."""
    text = (text or "").strip()
    if not text:
        return {"keywords": "", "max_price": 0, "min_grade": "C"}
    # 가격·등급 = 정규식으로 먼저 확정(모델 무관 안정적)
    price_rx, grade_rx = _extract_price(text), _extract_grade(text)
    keywords = text
    llm_price, llm_grade = 0, ""
    try:
        llm = get_llm().with_structured_output(Intent)
        r = llm.invoke(
            "당신은 중고 전자기기(노트북·맥·데스크탑/조립PC·스마트폰·태블릿) 검색 요청 분석기입니다. "
            "기기 종류와 무관하게 아래 요청에서 검색 조건을 추출하세요.\n"
            f"요청: \"{text}\"\n"
            "- keywords: 실제 검색할 모델/브랜드/스펙. **화면크기(13/15/16인치)·칩·용량(256/512)·RAM·"
            "출시연도(2024/2025) 등 스펙 토큰은 반드시 유지**하라(예: '맥북 에어 13 m4', '2025 그램 16', "
            "'갤럭시 s24 울트라 512', 'rtx4070 조립pc'). "
            "단 가격·등급·형용사('상태좋은'/'깨끗한')·'찾아줘'·플랫폼명만 빼라.\n"
            "- max_price: 최대 가격을 원 단위 정수로(100만원→1000000). 없으면 0.\n"
            "- min_grade: S/A/B/C 중. '깨끗한/A급 이상'이면 A, '미개봉'이면 S, 없으면 C.")
        keywords = (r.keywords or "").strip() or text
        llm_price = max(0, r.max_price or 0)
        llm_grade = r.min_grade.upper() if (r.min_grade or "").upper() in ("S", "A", "B", "C") else ""
    except Exception:
        pass
    # 연식(출시연도) 안전망: LLM이 빠뜨려도 원문의 '20XX'(2015~2029)를 키워드에 보존
    # (예 '2025 그램 16' → keywords에 2025 유지 → 연식 필터/비교군이 동작)
    yr = re.search(r"(?<!\d)(20(?:1[5-9]|2[0-9]))(?!\d)", text)
    if yr and yr.group(1) not in keywords:
        keywords = f"{keywords} {yr.group(1)}".strip()
    # 정규식 우선(확실), 없으면 LLM 값, 그래도 없으면 기본
    return {"keywords": keywords,
            "max_price": price_rx or llm_price,
            "min_grade": grade_rx or llm_grade or "C"}


if __name__ == "__main__":
    for t in ["깨끗한 맥북 에어 m2 100만원 이하로 찾아줘", "asus tuf a14 150만원 B급 이상 택배",
              "미개봉 갤럭시북6 프로"]:
        print(t, "→", parse_request(t))
