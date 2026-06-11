"""
장기 사용자 메모리 (cross-session, 파일 영속).
LangGraph 메모리 모델 관점: MemorySaver=단기(thread 내), 이 모듈=장기(세션 넘어 유지).

저장: data/user_memory.json
  { user_id: {preferences:{max_price_avg, grade_pref, query_counts},
              history:[{ts,query,criteria,n}], seen:{listing_id: ts}} }
효용: ① 재스캔 시 '새로 뜬 매물만' 알림 ② 검색이력 ③ 선호(가격대/등급) 학습.
"""
from __future__ import annotations
from src.config import DATA_DIR
from src.tools.jsonstore import load_json, save_json, _LOCK   # 스레드 안전 + atomic

MEM_FILE = DATA_DIR / "user_memory.json"


def listing_id(it: dict) -> str:
    """매물 고유 식별자 (중복/본것 판별용)."""
    return it.get("url") or f"{it.get('platform')}|{it.get('title')}|{it.get('price')}"


def _load() -> dict:
    return load_json(MEM_FILE, {})   # 손상 시 {} 폴백


def _save(d: dict):
    save_json(MEM_FILE, d)           # atomic write


def get_memory(user_id: str = "default") -> dict:
    d = _load()
    return d.get(user_id, {"preferences": {}, "history": [], "seen": {}})


def set_region(user_id: str, region: str):
    """당근 '내 동네'(동명-코드) 저장 — 개인화."""
    with _LOCK:   # load-modify-save 원자화
        d = _load()
        u = d.setdefault(user_id, {"preferences": {}, "history": [], "seen": {}})
        u["preferences"]["daangn_region"] = region
        _save(d)


def get_region(user_id: str = "default") -> str:
    return get_memory(user_id).get("preferences", {}).get("daangn_region", "")


def record_search(user_id: str, query: str, criteria: dict, listings: list[dict], ts: str):
    """검색 기록 + 선호 학습 + 본 매물 표시. (load-modify-save 원자화 — lost update 방지)"""
    with _LOCK:
        d = _load()
        u = d.setdefault(user_id, {"preferences": {}, "history": [], "seen": {}})
        u["history"].insert(0, {"ts": ts, "query": query,
                                "max_price": criteria.get("max_price"),
                                "min_grade": criteria.get("min_grade"), "n": len(listings)})
        u["history"] = u["history"][:20]
        # 선호 학습: 검색어 빈도 + 평균 가격상한 + 등급 선호
        pref = u["preferences"]
        qc = pref.setdefault("query_counts", {})
        if query:
            qc[query] = qc.get(query, 0) + 1
        mp = [h["max_price"] for h in u["history"] if h.get("max_price")]
        if mp:
            pref["max_price_avg"] = int(sum(mp) / len(mp))
        if criteria.get("min_grade"):
            pref["grade_pref"] = criteria["min_grade"]
        # 본 매물 표시
        for it in listings:
            u["seen"][listing_id(it)] = ts
        _save(d)


def split_new(user_id: str, listings: list[dict]) -> tuple[list[dict], list[dict]]:
    """이미 본 것 / 새로 뜬 것 분리. (재스캔 시 '새 매물만' 알림용)"""
    seen = get_memory(user_id).get("seen", {})
    new = [it for it in listings if listing_id(it) not in seen]
    old = [it for it in listings if listing_id(it) in seen]
    return new, old


def recent_searches(user_id: str = "default", n: int = 5) -> list[dict]:
    return get_memory(user_id).get("history", [])[:n]


def preferences(user_id: str = "default") -> dict:
    return get_memory(user_id).get("preferences", {})


if __name__ == "__main__":
    # 간단 동작 확인
    record_search("test", "맥북 에어 m2", {"max_price": 1000000, "min_grade": "B"},
                  [{"url": "u1", "title": "a", "price": 1}, {"url": "u2", "title": "b", "price": 2}], ts="2026-06-05T10:00:00")
    new, old = split_new("test", [{"url": "u2"}, {"url": "u3"}])
    print("새 매물:", [x["url"] for x in new], "| 본 매물:", [x["url"] for x in old])
    print("최근검색:", recent_searches("test"))
    print("선호:", preferences("test"))
