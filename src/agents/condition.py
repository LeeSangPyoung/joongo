"""
상태평가 — 매물 제목/설명에서 상태 등급(S/A/B/C) 판정.
RAG(상태등급 기준) + Few-shot 프롬프트 + Structured Output.
"""
from __future__ import annotations
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent))

from pydantic import BaseModel, Field
from src.config import get_llm
from src.rag.store import search, rag_labels


class ConditionResult(BaseModel):
    grade: str = Field(description="'S' | 'A' | 'B' | 'C' | '정보부족' 중 하나")
    battery: str = Field(description="배터리 정보(사이클/성능). 없으면 '정보없음'")
    signals: list[str] = Field(description="등급 판단 근거가 된 상태 키워드들")
    reason: str = Field(description="1문장 판정 근거")


_FEWSHOT = """[Few-shot 예시] 입력(상태 키워드) → 등급 (노트북·데스크탑·스마트폰·태블릿 공통):
- "맥북에어 M2 미개봉 새제품 풀박스" → S (미개봉/새제품/풀박스)
- "아이폰 15 프로 미개봉 자급제" → S (미개봉/새제품)
- "맥북프로 14 M1Pro A급 생활기스 거의없음 배터리 95%" → A (A급/생활기스 적음/배터리 양호)
- "갤럭시 S24 울트라 S급 액정 무파손 배터리 성능 100%" → A (액정 깨끗/배터리 최상)
- "아이폰 13 잔기스 있고 배터리 성능 84%" → B (잔기스/배터리 성능 다소 낮음)
- "갤럭시탭 S8 액정 멍/잔상 있음" → B (액정 멍/번인 흔적)
- "아이폰 12 액정 깨짐 + 후면 파손, 사제 배터리 교체" → C (액정/후면 파손·사제수리)
- "맥북프로 액정 변색 + 사설수리, 배터리 78%" → C (액정변색/사설수리/배터리 낮음)
- "침수 이력 / 메인보드 수리" → C (침수·주요수리 = 큰 감점)
- "팝니다" → 정보부족 (상태 단서 없음)"""


def assess_condition(listing: dict, vision_hint: dict | None = None) -> dict:
    title = listing.get("title", "")
    desc = (listing.get("description", "") or "")[:800]
    vtxt = ""
    if vision_hint and not vision_hint.get("error"):
        vtxt = (f"손상수준={vision_hint.get('damage_level')}, "
                f"사진단서={vision_hint.get('visible_points')}, "
                f"배터리사진={vision_hint.get('battery_in_photo')}, 코멘트={vision_hint.get('note')}")
    rag_hits = search("상태 등급 판정 기준 키워드 배터리 액정 침수", k=2)
    rag_ctx = "\n".join(rag_hits)
    llm = get_llm().with_structured_output(ConditionResult)
    prompt = f"""당신은 중고 전자기기(노트북·데스크탑·스마트폰·태블릿) 상태 감정사입니다. 매물 제목+본문+사진분석을 종합해 상태 등급을 판정하세요.

[상태 등급 기준(RAG)]
{rag_ctx}

{_FEWSHOT}

[판정할 매물]
제목: {title}
본문: {desc or '(본문 없음)'}
사진분석(비전): {vtxt or '(사진분석 없음)'}

규칙: 제목·본문·사진분석의 단서(배터리 성능/사이클, 기스/파손/액정, 구성품 등)를 종합. 단서가 전혀 없을 때만 '정보부족'. 과장 표기 가능성도 감안."""
    r = llm.invoke(prompt)
    grade, signals, reason = r.grade, list(r.signals), r.reason
    # 결함 키워드(부품용·고장·파손·침수·잠금 등)면 무조건 C급 강등 (추천에서 자연 제외)
    from src.tools.preprocess import is_defective
    if is_defective(f"{title} {desc}"):
        grade = "C"
        signals = ["⚠️ 부품용/고장 의심"] + signals
        reason = "부품용·고장·파손 등 결함 신호 감지 → C급(추천 제외). " + reason
    return {"grade": grade, "battery": r.battery, "signals": signals,
            "reason": reason, "rag": rag_labels(rag_hits)}


if __name__ == "__main__":
    import json
    cache = pathlib.Path(__file__).resolve().parent.parent.parent / "data" / "listings_cache.json"
    from src.tools.preprocess import clean_listings
    listings = clean_listings(json.loads(cache.read_text(encoding="utf-8")))
    # 다양한 상태 키워드가 있는 매물 골라 테스트
    import re
    picks, seen = [], set()
    for kw in ["미개봉", "A급", "잔기스", "배터리", "수리", "풀박"]:
        for it in listings:
            if kw in it["title"] and it["title"] not in seen:
                picks.append(it); seen.add(it["title"]); break
    for s in picks[:6]:
        r = assess_condition(s)
        print(f"\n[{r['grade']:4}] {s['title'][:48]}")
        print(f"   배터리={r['battery']} | 신호={r['signals']}")
        print(f"   {r['reason']}")
