"""
사기탐지 — 매물의 사기/위험 가능성 진단.
룰(적정가 대비 과도 저가 + 위험 키워드) + RAG(사기 패턴) + LLM 종합.
"""
from __future__ import annotations
import sys, pathlib, re
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent))

from pydantic import BaseModel, Field
from src.config import get_llm
from src.rag.store import search, rag_labels
from src.agents.pricing import find_comparables, _stats

class FraudExplain(BaseModel):
    """사기위험 설명 — 구조화 출력(다른 에이전트와 일관). 점수/등급은 룰 기반 결정론."""
    reason: str = Field(description="사기 위험에 대한 1~2문장 한국어 설명 (가격 적정성은 언급 금지)")


# 위험 키워드 (룰 기반 가점)
_RISK_KW = ["급처", "오늘만", "선입금", "택배만", "직거래x", "직거래 안", "카톡",
            "텔레", "안전결제x", "현금만", "계좌이체만", "빠른거래", "당일", "잠수"]


def _rule_signals(listing: dict, all_listings: list[dict]) -> dict:
    """룰 기반 위험 신호 수집."""
    title = (listing.get("title") or "")
    t = title.lower().replace(" ", "")
    signals = []

    # 1) 적정가 대비 저가율
    comps, _ = find_comparables(listing, all_listings)
    stats = _stats(comps)
    discount = None
    if stats and stats["median"]:
        discount = round((stats["median"] - listing["price"]) / stats["median"] * 100)
        if discount >= 30:
            signals.append(f"적정가 대비 {discount}% 저가(고위험 저가)")
        elif discount >= 15:
            signals.append(f"적정가 대비 {discount}% 저가(주의)")

    # 2) 위험 키워드
    for kw in _RISK_KW:
        if kw.replace(" ", "") in t:
            signals.append(f"위험키워드:{kw}")

    # 3) 사진 도용/중복 (같은 이미지가 여러 매물에)
    dup = listing.get("dup_count", 1)
    if dup and dup >= 3:
        signals.append(f"동일사진 {dup}건(도용 의심)")
    elif dup == 2:
        signals.append("동일사진 2건(중복 의심)")

    return {"signals": signals, "discount_pct": discount,
            "median": stats["median"] if stats else None, "dup_count": dup}


def _score_to_risk(score: int) -> str:
    return "위험" if score >= 55 else "주의" if score >= 25 else "안전"


def assess_fraud(listing: dict, all_listings: list[dict], price_verdict: str = "") -> dict:
    """위험도/점수는 룰 기반(결정론적), 설명 문구는 LLM(실패 시 폴백).
    price_verdict: 시세 에이전트의 스펙보정 판정. '적정/비쌈'이면 raw 할인은 스펙차로 설명되므로
    '저가 미끼' 감점을 적용하지 않음(정상 저스펙 매물을 사기로 오판하던 버그 수정)."""
    rule = _rule_signals(listing, all_listings)
    disc = rule["discount_pct"] or 0
    kw_signals = [s for s in rule["signals"] if s.startswith("위험키워드")]

    # 결정론적 점수 — '사기 신호' 위주(키워드·사진도용·비교불가·극단 저가). 평범한 '저렴'은
    # 시세 탭이 담당하므로 사기 점수에 안 반영(비슷한 매물이 시세판정 따라 오락가락하던 문제 해소).
    score = 0
    if disc >= 40:
        score += 40   # 동일군 대비 40%+ 극단 저가 = 저가 미끼 의심 (15~40%는 정상 '저렴' 범위)
    score += min(len(kw_signals) * 15, 45)
    if rule["median"] is None:
        score += 10  # 시세 비교 불가(정보부족)
    dup = rule.get("dup_count", 1)
    if dup >= 3:
        score += 30   # 사진 도용 강한 신호
    elif dup == 2:
        score += 12
    score = min(score, 100)
    risk = _score_to_risk(score)

    # 저가율 방향 설명 (극단 저가만 미끼 경고, 평범한 저렴은 정상으로 표기)
    if disc >= 40:
        disc_desc = f"시세보다 {disc}% 매우 저렴 — 저가 미끼 사기 의심 구간"
    elif disc > 0:
        disc_desc = f"시세보다 {disc}% 저렴 (정상 범위 — 가격발 사기위험 낮음)"
    elif disc == 0:
        disc_desc = "시세와 비슷한 가격"
    else:
        disc_desc = f"시세보다 {abs(disc)}% 비쌈 — 저가 미끼 사기 위험은 낮음"
    reason = f"{disc_desc}. 위험신호: {rule['signals'] or '없음'}."
    advice = "직거래+실물확인 또는 안전결제(에스크로) 권장. 시세보다 과도히 싸면 사유 확인."
    rag_hits = search("사기 패턴 위험 신호 너무 싼 매물 예방 안전거래 잠금 분실폰 할부 선입금", k=2)
    try:
        rag_ctx = "\n".join(rag_hits)
        llm = get_llm().with_structured_output(FraudExplain)   # 구조화 출력
        out = llm.invoke(
            f"""중고거래 '사기 위험'만 1~2문장으로 설명하라. 사기 판정등급은 이미 '{risk}'로 정해졌다.
중요: 가격이 적정한지/비싼지(시세 적정성)는 절대 언급하지 마라 — 그건 별도 '시세' 분석이 담당한다.
저가 미끼 사기는 '시세보다 과도하게 쌀 때' 위험하다. 이 매물은 {disc_desc}.
위험신호: {rule['signals'] or '없음'}.
{('사기패턴 참고: ' + rag_ctx[:400]) if rag_ctx else ''}"""
        )
        if out and out.reason.strip():
            reason = out.reason.strip()
    except Exception as e:
        reason += f" (LLM 설명 생략: {type(e).__name__})"

    return {"risk": risk, "score": score, "reason": reason, "advice": advice,
            "rule_signals": rule["signals"], "discount_pct": disc, "rag": rag_labels(rag_hits)}


if __name__ == "__main__":
    import json
    cache = pathlib.Path(__file__).resolve().parent.parent.parent / "data" / "listings_cache.json"
    from src.tools.preprocess import clean_listings
    listings = clean_listings(json.loads(cache.read_text(encoding="utf-8")))
    air_m2 = sorted([it for it in listings if it["model_key"] == "air/m2/13"], key=lambda x: x["price"])
    risky = next((it for it in listings if any(k in it["title"] for k in ["급처", "선입금", "택배만", "오늘만"])), None)
    samples = [air_m2[0], air_m2[len(air_m2)//2]] + ([risky] if risky else [])  # 최저가 / 중간가 / 위험키워드
    for s in samples:
        r = assess_fraud(s, listings)
        print(f"\n[{r['risk']:3} {r['score']:3}점] {s['title'][:45]} | {s['price']:,}원")
        print(f"   근거: {r['reason']}")
        print(f"   주의: {r['advice']}")
