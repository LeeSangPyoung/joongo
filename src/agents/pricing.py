"""
시세분석 — 매물의 적정가 판정.
분포(같은 모델 매물들의 중앙값/사분위) + RAG 근거(감가 기준) + LLM 판정을 결합.
"""
from __future__ import annotations
import sys, pathlib, statistics
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent))

from pydantic import BaseModel, Field
from src.config import get_llm
from src.rag.store import search, rag_labels
from src.tools.preprocess import model_key, is_available


def _stats(items: list[dict]) -> dict | None:
    prices = sorted(it["price"] for it in items)
    if len(prices) < 3:
        return None
    n = len(prices)
    return {"n": n, "median": int(statistics.median(prices)),
            "q1": prices[n // 4], "q3": prices[(3 * n) // 4],
            "min": prices[0], "max": prices[-1]}


def _parse_won(s: str) -> int | None:
    """'95만'/'95.5만'/'950,000' → 원(int). 실패 시 None."""
    import re
    s = (s or "").replace(",", "")
    m = re.search(r"(\d+(?:\.\d+)?)\s*만", s)
    if m:
        return int(float(m.group(1)) * 10000)
    m = re.search(r"(\d{5,})", s)
    return int(m.group(1)) if m else None


def _parse_won_range(s: str) -> tuple[int, int] | None:
    """'800,000~950,000원' / '80만~95만원' → (low, high) 원. 실패 시 None."""
    import re
    parts = re.split(r"[~∼\-–]", (s or "").replace(" ", ""))
    nums = [n for n in (_parse_won(p) for p in parts) if n]
    return (min(nums), max(nums)) if nums else None


def _spec_anomaly(m: dict) -> str:
    """애플실리콘 맥의 '사실상 없는' 스펙 조합 감지(오기재·허위 의심). 반환=사유(없으면 '').
    M4/M5·Pro/Max 칩이나 16인치는 8GB RAM 구성이 없음(최소 16~24GB)."""
    chip = (m.get("chip") or "").lower()
    ram = (m.get("ram") or "").lower()
    size = m.get("size")
    if ram == "8gb" and (chip in ("m4", "m5") or "_pro" in chip or "_max" in chip or size == "16"):
        label = chip.upper().replace("_", " ") if chip else (f"{size}인치 맥북프로" if size == "16" else "이 모델")
        return f"{label}는 8GB RAM 구성이 없음(최소 16GB+)"
    return ""


import re as _re


def _line_tier(title: str) -> str | None:
    """윈도우 노트북 '등급' 추정 (저가형이 고가형 median에 눌리지 않게 비교군 분리용).
    삼성 갤럭시북 모델코드 NT5xx=엔트리/NT7xx=메인/NT9xx=프로, 그리고 '프로' 표기."""
    t = (title or "").lower()
    if _re.search(r"nt9\d{2}", t) or "프로" in t or "galaxybook pro" in t or "북 프로" in t:
        return "pro"
    if _re.search(r"nt7\d{2}", t):
        return "mid"
    if _re.search(r"nt[45]\d{2}", t):
        return "entry"
    return None


def find_comparables(listing: dict, all_listings: list[dict], query: str = "") -> tuple[list[dict], str]:
    """비교군 선정. 맥=스펙 단위(칩+사이즈→RAM/SSD), 비맥=검색어(라인)+연식+등급 단위."""
    m = listing.get("model", {})
    # 비맥(라인/칩 파싱 안 됨)인데 검색어 있으면 → 같은 라인(검색어 매칭)끼리 비교
    if query and not m.get("line"):
        from src.tools.preprocess import title_matches
        grp = [it for it in all_listings if title_matches(it.get("title", ""), query)]
        if len(grp) >= 3:
            # 검색라인 그룹은 연식·등급·RAM/CPU/SSD가 제각각(중앙값이 사양 범벅)이라, 같은
            # '연식'과 '등급(엔트리/메인/프로)'끼리 좁혀 중앙값을 정상화한다(각 단계 3건 미만이면 폴백).
            #  → 저가 베이스 모델이 고가 프로 섞인 중앙값에 눌려 '판단보류' 오판되던 문제 해소.
            # '사양 혼합' 표시 유지: 좁힌 뒤에도 RAM/SSD는 섞이므로 LLM 스펙보정 판정을 쓴다.
            notes = []
            ty = m.get("year")
            if ty:
                g2 = [it for it in grp if (it.get("model") or {}).get("year") == ty]
                if len(g2) >= 3:
                    grp = g2
                    notes.append(f"{ty}년형")
            tier = _line_tier(listing.get("title", ""))
            if tier:
                g3 = [it for it in grp if _line_tier(it.get("title", "")) == tier]
                if len(g3) >= 3:
                    grp = g3
                    notes.append({"entry": "엔트리", "mid": "메인", "pro": "프로"}[tier])
            suffix = (" " + "·".join(notes)) if notes else ""
            return grp, f"검색라인 '{query}'{suffix} {len(grp)}건 (사양 혼합)"
    base = [it for it in all_listings
            if it.get("model", {}).get("line") == m.get("line")
            and it.get("model", {}).get("chip") == m.get("chip")
            and it.get("model", {}).get("size") == m.get("size")]
    # '알려진' 스펙 차원만으로 좁힌다 (미상 RAM/SSD를 같다고 매칭하지 않음 — 거짓 동일스펙 방지)
    tr, ts = m.get("ram"), m.get("ssd")
    grp, known = base, []
    if tr:
        g = [it for it in grp if it["model"].get("ram") == tr]
        if len(g) >= 3:
            grp = g
            known.append(f"RAM {tr.upper()}")
    if ts:
        g = [it for it in grp if it["model"].get("ssd") == ts]
        if len(g) >= 3:
            grp = g
            known.append(f"SSD {ts.upper()}")
    if known and len(grp) >= 3:
        miss = [x for x, v in [("RAM", tr), ("SSD", ts)] if not v]
        suffix = f" ·{'/'.join(miss)}미상" if miss else ""
        return grp, f"동일 {'·'.join(known)} {len(grp)}건{suffix}"
    return base, f"동일 칩/사이즈 {len(base)}건 (RAM/SSD 미상·혼합 — RAG 보정)"


class PriceVerdict(BaseModel):
    verdict: str = Field(description="'저렴' | '적정' | '비쌈' | '판단보류' 중 하나")
    fair_price_range: str = Field(description="적정가 범위 (예: '80만~95만원')")
    reason: str = Field(description="1~2문장 근거 (분포·감가 기준 인용)")


def assess_price(listing: dict, all_listings: list[dict], spec_note: str = "", query: str = "") -> dict:
    """매물 하나의 적정가 판정 반환 (스펙 인지). spec_note=비맥 라인 스펙티어, query=검색라인."""
    m = listing.get("model", {})
    comps, comp_label = find_comparables(listing, all_listings, query=query)
    cur = [c for c in comps if is_available(c)]          # 현재(판매중)
    past = [c for c in comps if not is_available(c)]     # 과거(판매완료/예약중)
    cur_stats, past_stats = _stats(cur), _stats(past)
    base = cur_stats or _stats(comps)                     # 판정 기준 = 현재(없으면 전체)
    rag_hits = search(f"{listing.get('title','')} 적정가 스펙별 가격 보정 감가", k=3)
    rag_ctx = "\n".join(rag_hits)
    if spec_note:  # 비맥(갤럭시북 등): 온디맨드 스펙티어 지식
        rag_ctx += "\n[라인 스펙 티어]\n" + spec_note
    try:  # 노트북/데스크탑/조립PC: 부품 가치(GPU/CPU/RAM/SSD) 보정 참고
        from src.tools.component_value import component_value_note
        cnote = component_value_note(m)
        if cnote:
            rag_ctx += "\n" + cnote
    except Exception:
        pass

    cur_txt = (f"현재(판매중) {cur_stats['n']}건 — 중앙값 {cur_stats['median']:,}원, Q1~Q3 {cur_stats['q1']:,}~{cur_stats['q3']:,}원"
               if cur_stats else "현재(판매중) 표본 부족")
    past_txt = (f"과거(판매완료) {past_stats['n']}건 — 중앙값 {past_stats['median']:,}원"
                if past_stats else "과거(판매완료) 표본 부족")
    if m.get("category") in ("phone", "tablet"):
        spec_txt = (f"종류={m.get('category')}, 브랜드={m.get('brand')}, "
                    f"모델={m.get('model')}, 저장용량={m.get('storage')}")
    elif m.get("category") == "desktop":
        spec_txt = (f"종류=데스크탑/조립PC, CPU={m.get('cpu')}, GPU={m.get('gpu')}, "
                    f"RAM={m.get('ram')}, SSD={m.get('ssd')}")
    else:
        spec_txt = (f"라인={m.get('line')}, 칩={m.get('chip')}, 크기={m.get('size')}, CPU={m.get('cpu')}, "
                    f"GPU={m.get('gpu')}, RAM={m.get('ram')}, SSD={m.get('ssd')}, GPU코어={m.get('gpu_core')}")

    llm = get_llm().with_structured_output(PriceVerdict)
    prompt = f"""당신은 중고 전자기기(노트북·스마트폰·태블릿) 시세 분석 전문가입니다. 아래 매물 가격이 적정한지 단계적으로 판단하세요.

[매물] 제목: {listing.get('title')}
[매물] 가격: {listing.get('price'):,}원
[매물] 파싱 스펙: {spec_txt}
[비교군 {comp_label}]
  - {cur_txt}
  - {past_txt}
[참고 지식(RAG) — 스펙별 가격 보정 기준 포함]
{rag_ctx}

[Few-shot 예시] 비교군 중앙값 대비 → 판정:
- 중앙값 100만, 매물 78만(22%↓) → 저렴
- 중앙값 100만, 매물 95만(5%↓) → 적정
- 중앙값 100만, 매물 125만(25%↑) → 비쌈
- 중앙값 100만, 매물 55만(45%↓·동일스펙) → 판단보류 (너무 싸 사기 의심)
- 현재 표본 2건뿐(부족) → 판단보류

판단 기준(중요):
- **적정가는 '현재(판매중)' 분포 기준**(실제 지금 사는 가격). '과거(판매완료)'는 시세 추세 참고(올랐나/내렸나).
- 비교군이 사양(GPU/CPU/RAM/SSD) 혼합이면 **위 '부품 시세 참고'로 이 매물 사양에 맞게 보정**해 비교하라.
  **특히 그래픽카드(GPU)가 가격을 크게 좌우** — 같은 모델·라인이라도 RTX 4080 vs 4060, RAM 16 vs 32, SSD 512 vs 1TB면 적정가가 수십만원 차이난다(고사양=상단 정상, 저사양/내장그래픽=하단).
- 데스크탑/조립PC는 **부품가 합산** 관점으로 보라(본체값 ≈ GPU+CPU+RAM+SSD+기본).
- 현재 기준가보다 15%↓ '저렴', 20%↑ '비쌈', 그 사이 '적정', 표본 매우 부족 시 '판단보류'.
반드시 현재/과거 분포 + **사양(특히 GPU) 보정** 근거를 들어 판정하라."""
    v = llm.invoke(prompt)
    verdict, reason = v.verdict, v.reason
    # 결정론적 정합성 보정: 중앙값보다 현저히 싼데 '비쌈'은 모순, 과도 저가는 '판단보류'(미끼 의심)
    # 단, 중앙값 기반 보정은 '동일 스펙(RAM+SSD 일치)' 비교군일 때만 — 혼합/미상군 중앙값은
    # 이 매물(저사양일 수 있음)엔 기준이 안 됨(저사양이 고스펙 섞인 중앙값보다 싼 건 당연) → LLM 스펙보정 판정 신뢰
    med = (base or {}).get("median")
    price = listing.get("price") or 0
    spec_mixed = ("혼합" in comp_label) or ("미상" in comp_label)
    # 등급 불일치 감지: 이 매물이 비교군 다수 등급보다 낮고(엔트리인데 비교군은 프로 위주) 동급 표본도
    # 부족하면 → LLM 적정가(상위사양 기준)가 과대평가됨 → '저가 미끼' 오판 방지에 사용.
    _rank = {"entry": 1, "mid": 2, "pro": 3}
    _lt = _line_tier(listing.get("title", ""))
    _gt = [t for t in (_line_tier(c.get("title", "")) for c in comps) if t]
    _grp_top = max((_rank[t] for t in _gt), default=0)
    lower_tier = bool(_lt and _grp_top and _rank[_lt] < _grp_top and _gt.count(_lt) < 3)
    if med and price and not spec_mixed:
        ratio = price / med
        if ratio < 0.6:        # 동일군 대비 40%+ 저가 = 의심스럽게 쌈 → '판단보류'(미끼 의심)
            verdict = "판단보류"
            # LLM 원문(간혹 '비쌈' 등 모순 표현)을 버리고 깔끔한 결정론적 설명으로 교체
            reason = (f"동일 비교군 중앙값({med:,}원)보다 {round((1 - ratio) * 100)}% 낮은 가격이에요. "
                      f"적정 시세보다도 한참 싸서 정상 거래로 보기 어려워요 → '판단보류'(저가 미끼 사기 의심). "
                      f"싸다고 좋은 게 아니라 왜 이 가격인지 사유 확인이 필요해요.")
        elif verdict == "비쌈" and ratio < 0.95:   # 중앙값보다 싼데 '비쌈'은 LLM 오판 → 보정
            verdict = "저렴"
            reason = f"동일 비교군 중앙값({med:,}원)보다 낮은 가격 — 저렴한 편이에요. " + reason
        # 근거-판정 정합성: LLM 근거 문장이 판정과 모순되면(저렴/적정인데 '비쌈', 비쌈인데 '저렴/싼')
        # 결정론 문구로 교체. (예: 700k가 1M·1.2M보다 싼데 근거 끝이 '...이므로 비쌈'이던 모순 제거)
        if ((verdict in ("저렴", "적정") and _re.search(r"비쌈|비싸", reason))
                or (verdict == "비쌈" and _re.search(r"저렴|(?<!비)싼\s*편|낮은\s*가격", reason))):
            pct = round((1 - ratio) * 100)
            if verdict == "저렴":
                reason = f"현재 판매중 동일 스펙 중앙값({med:,}원)보다 {pct}% 낮아 저렴한 편이에요."
            elif verdict == "적정":
                reason = f"현재 판매중 동일 스펙 중앙값({med:,}원) 부근의 적정한 가격이에요."
            else:
                reason = f"현재 판매중 동일 스펙 중앙값({med:,}원)보다 {abs(pct)}% 높아 비싼 편이에요."
    elif spec_mixed and price:
        # 혼합/미상 비교군: 중앙값은 이 매물 사양엔 무의미 → LLM '스펙보정 적정가' 기준으로 일관 판정(근거도 교체)
        rng = _parse_won_range(v.fair_price_range)
        if rng:
            lo, hi = rng
            # 중앙값 정합성(맥 제외): 같은 라인 중앙값보다도 한참 싼데 LLM이 '비쌈'이라면 LLM이 사양을
            # 저평가한 것(예: 갤럭시북 프로를 i5로 읽어 65만으로 추정) → '비쌈'은 모순이므로 '저렴'으로 보정.
            below_med = bool(med and price < med * 0.85 and m.get("category") != "mac")
            if below_med and price > hi * 1.15:
                verdict = "저렴"
                reason = (f"같은 라인 시세(현재 중앙값 {med:,}원)보다 낮아 저렴한 편이에요. "
                          f"(읽은 사양 기준 LLM 추정가는 {v.fair_price_range}였지만, 실제 동일 라인 시세가 더 높습니다 "
                          f"— 정확한 CPU/RAM/SSD 확인 권장)")
            elif price > hi * 1.15:
                verdict = "비쌈"
                reason = f"이 매물 사양 기준 적정가는 {v.fair_price_range}인데, 매물가 {price:,}원은 그보다 높아요(사양 대비 비쌈)."
            elif price < lo * 0.65:
                if lower_tier and price >= lo * 0.3:
                    # 저가형 등급이 상위사양 위주 비교군보다 싼 건 정상 → '미끼'로 단정 금지(동급 표본 부족).
                    verdict = "적정"
                    reason = ("이 매물은 저가형 등급(엔트리/메인)이라 프로·고사양 위주 비교군 중앙값보다 낮은 게 정상이에요. "
                              "동급 표본이 적어 정밀 시세는 제한적이지만, 등급을 감안하면 무난한 가격으로 보입니다. "
                              "정확한 CPU/RAM/SSD를 확인하면 더 정확해요.")
                else:
                    verdict = "판단보류"
                    reason = f"사양 기준 적정가({v.fair_price_range})보다도 훨씬 싸요 → 왜 이 가격인지 사유 확인 필요(저가 미끼 가능)."
            elif price < lo * 0.9:
                verdict = "저렴"
                reason = f"이 매물 사양 기준 적정가({v.fair_price_range})보다 낮아 저렴한 편이에요."
            else:
                verdict = "적정"
                reason = f"이 매물 사양(8GB·256GB 등 포함) 기준 적정가 {v.fair_price_range} 범위로, 적정한 가격이에요."
    # 스펙 모순 감지(최우선): M4/M5·Pro/Max·16"인데 8GB 등 실존하지 않는 조합 → 오기재/허위 의심 → 판단보류
    anomaly = _spec_anomaly(m)
    if anomaly:
        verdict = "판단보류"
        reason = (f"⚠️ 스펙 표기 의심 — {anomaly}. 실존하지 않는 구성이라 오기재·허위 매물 가능성이 있어요. "
                  f"시세 판정보다 먼저 판매자에게 정확한 RAM/모델을 확인하세요.")
    return {"verdict": verdict, "fair_price_range": v.fair_price_range,
            "reason": reason, "stats": base, "comparable": comp_label,
            "current_stats": cur_stats, "past_stats": past_stats,
            "rag": rag_labels(rag_hits) + (["라인 스펙티어(온디맨드)"] if spec_note else []),
            "model_key": listing.get("model_key")}


if __name__ == "__main__":
    import json
    cache = pathlib.Path(__file__).resolve().parent.parent.parent / "data" / "listings_cache.json"
    from src.tools.preprocess import clean_listings
    listings = clean_listings(json.loads(cache.read_text(encoding="utf-8")))

    # air/m2/13 매물 중 저렴한 것 / 비싼 것 하나씩 테스트
    air_m2 = [it for it in listings if it["model_key"] == "air/m2/13"]
    air_m2.sort(key=lambda x: x["price"])
    samples = [air_m2[0], air_m2[len(air_m2)//2], air_m2[-1]]  # 최저/중간/최고
    for s in samples:
        print(f"\n{'='*60}\n매물: {s['title'][:45]} | {s['price']:,}원 [{s['platform']}]")
        r = assess_price(s, listings)
        print(f"  판정: {r['verdict']} | 적정가: {r['fair_price_range']}")
        print(f"  근거: {r['reason']}")
