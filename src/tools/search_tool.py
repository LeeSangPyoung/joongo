"""
매물 검색 도구 (LangChain @tool) — 수집 에이전트가 Tool Calling 으로 호출.
기본은 캐시(data/listings_cache.json) 사용 → 네트워크 없이도 동작(안 빠그라짐).
"""
from __future__ import annotations
import json, pathlib
from langchain_core.tools import tool
from src.tools.preprocess import clean_listings, is_available, title_matches

_CACHE = pathlib.Path(__file__).resolve().parent.parent.parent / "data" / "listings_cache.json"


def load_clean_listings() -> list[dict]:
    return clean_listings(json.loads(_CACHE.read_text(encoding="utf-8")))


def search_listings_raw(keywords: str, max_price: int = 0, available_only: bool = True) -> list[dict]:
    """검색 핵심 로직 (직접 호출용). keywords 공백구분 토큰이 모두 제목에 포함되면 매칭.
    available_only=True 면 예약중/판매완료 제외(추천 후보용). 적정가 분포 계산엔 전체를 쓰므로 영향 없음."""
    items = load_clean_listings()
    res = []
    for it in items:
        if available_only and not is_available(it):
            continue
        if title_matches(it["title"], keywords):   # 동의어+완화 매칭
            if max_price and it["price"] > max_price:
                continue
            res.append(it)
    res.sort(key=lambda x: x["price"])
    return res


@tool
def search_listings(keywords: str, max_price: int = 0) -> str:
    """중고 매물 캐시에서 keywords(공백 구분)에 모두 맞는 매물을 검색한다.
    max_price>0 이면 그 가격 이하만. 결과를 JSON 리스트(최대 40건)로 반환한다."""
    res = search_listings_raw(keywords, max_price)
    return json.dumps(res[:40], ensure_ascii=False)
