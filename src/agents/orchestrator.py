"""
오케스트레이터 — LangGraph 멀티에이전트 통합.
흐름: collect(ReAct+Tool) → analyze(시세/상태/사기) → rank(내 조건 매칭+종합점수) → notify
Memory: MemorySaver + thread_id (사용자별 watchlist/맥락 유지).
"""
from __future__ import annotations
import sys, pathlib, json
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent))

import re, operator, os
from typing import TypedDict, Annotated
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver
from langgraph.prebuilt import create_react_agent
from langgraph.types import Send

from src.config import get_llm, get_callbacks, DATA_DIR
from src.tools.search_tool import search_listings, search_listings_raw, load_clean_listings
from src.agents.pricing import assess_price
from src.agents.condition import assess_condition
from src.agents.fraud import assess_fraud
from src.agents.vision import assess_vision

_GRADE_RANK = {"S": 4, "A": 3, "B": 2, "C": 1, "정보부족": 0}
import os
MAX_ANALYZE = int(os.getenv("MAX_ANALYZE", "4"))   # 정밀분석 후보 수
VISION_LIMIT = int(os.getenv("VISION_LIMIT", "1")) # 사진분석 대상 수(무료 30k TPM 보호; Azure는 .env로 2~3)


def battery_score(battery_text: str, category: str = "laptop") -> tuple[int, str]:
    """배터리 성능%/사이클 파싱 → 가점/감점 + 설명. 사이클 기준은 기기별로 다름(폰은 수명 사이클이 훨씬 큼)."""
    t = battery_text or ""
    health = re.search(r"(\d{2,3})\s*%", t)
    cycles = re.search(r"(\d{1,4})\s*(?:회|사이클|cycle)", t)   # 1자리 사이클(예 '7회')도 인식
    if health:   # 성능/최대용량 % — 모든 기기 공통
        h = int(health.group(1))
        if h >= 95: return 12, f"배터리 {h}%(최상)"
        if h >= 90: return 8, f"배터리 {h}%(양호)"
        if h >= 85: return 4, f"배터리 {h}%(보통)"
        if h >= 80: return 0, f"배터리 {h}%(주의)"
        return -12, f"배터리 {h}%(낮음)"
    if cycles:
        c = int(cycles.group(1))
        if category in ("phone", "tablet"):   # 폰/태블릿: 정상 수명 ~1000 사이클
            if c <= 200: return 10, f"사이클 {c}회(매우좋음)"
            if c <= 400: return 6, f"사이클 {c}회(좋음)"
            if c <= 800: return 0, f"사이클 {c}회(보통)"
            return -10, f"사이클 {c}회(높음)"
        if c <= 100: return 10, f"사이클 {c}회(적음)"   # 노트북/맥 기준
        if c <= 300: return 5, f"사이클 {c}회(보통)"
        if c <= 500: return 0, f"사이클 {c}회(다소높음)"
        return -10, f"사이클 {c}회(높음)"
    return 0, "배터리정보없음"


class State(TypedDict, total=False):
    request: str                           # 사용자 자연어 요청
    criteria: dict                         # {keywords, max_price, min_grade, platforms}
    listings: list                         # 수집된 후보
    analyzed: Annotated[list, operator.add]  # 병렬 분석 결과 누적(map-reduce 리듀서)
    results: list                          # 랭킹 + 알림 플래그


# ---- 1) 수집: ReAct 에이전트가 요청을 해석해 search 도구 호출 ----
def _collector_tools():
    """USE_MCP=1(기본)이면 MCP 서버 경유 검색도구, 실패/off면 로컬 도구."""
    if os.getenv("USE_MCP", "1") == "1":
        try:
            from src.mcp_integration.client import search_listings_mcp
            return [search_listings_mcp]
        except Exception as e:
            print(f"[MCP] 도구 로드 실패→로컬 폴백: {type(e).__name__}: {e}")
    return [search_listings]


def collect_node(state: State) -> dict:
    req = state["request"]
    crit = state.get("criteria", {})
    plats = crit.get("platforms")  # 선택 플랫폼(없으면 전체)
    agent = create_react_agent(get_llm(), _collector_tools())
    sys_hint = ("사용자의 중고 매물 검색 요청을 해석해 search_listings 도구를 호출하라. "
                "keywords 는 핵심 모델 키워드만(예: '맥북 에어 m2'). 가격 상한이 있으면 max_price 에 정수(원)로.")
    listings = []
    try:
        out = agent.invoke({"messages": [("system", sys_hint), ("user", req)]})
        for m in out["messages"]:
            if m.__class__.__name__ == "ToolMessage":
                try:
                    listings = json.loads(m.content)
                except Exception:
                    pass
    except Exception as e:
        print(f"[collect] ReAct 실패→직접검색 폴백: {type(e).__name__}")
    if not listings:  # 폴백: 도구 직접 호출
        listings = search_listings_raw(crit.get("keywords") or req, crit.get("max_price", 0))
    # 실시간 수집: 매번 새로 긁어 '현재 살아있는 매물'을 앞에 배치 → 분석 후보가 현재 매물이 되게.
    # (캐시만 쓰면 내려간/판매완료된 stale 매물이 계속 보임. 캐시는 시세 분포 계산용으로 유지.)
    # DEMO_FREEZE=1 이면 재수집 생략 → 매 검색 결과 고정(데모 안정).
    try:
        if os.getenv("DEMO_FREEZE", "0") != "1":
            from src.tools.collectors import collect_all
            from src.tools.jsonstore import _LOCK, load_json, save_json
            kw = crit.get("keywords") or req
            live = collect_all([kw], daangn_region=crit.get("daangn_region") or "역삼동-6035")
            if live:
                cp = DATA_DIR / "listings_cache.json"
                with _LOCK:   # atomic (동시 검색/스캔 경쟁 방지)
                    ex = load_json(cp, [])
                    key = {(x.get("platform"), x.get("title"), x.get("price")) for x in live}
                    rest = [x for x in ex if (x.get("platform"), x.get("title"), x.get("price")) not in key]
                    save_json(cp, live + rest)   # 현재 매물(live) 앞, stale(rest)는 뒤(시세용)
                listings = search_listings_raw(kw, crit.get("max_price", 0))
                print(f"[실시간 수집] '{kw}' {len(live)}건 — 현재 매물 우선")
    except Exception as e:
        print(f"[실시간 수집] 스킵(캐시 사용): {type(e).__name__}")
    # 플랫폼 필터 (후보만; 적정가 분포는 전체 사용)
    if plats is not None:
        listings = [l for l in listings if l.get("platform") in plats]
    # ---- 생존 사전확인 + 상세 보강 (비전 슬롯이 '죽은 매물'에 낭비되지 않게) ----
    # 예전: dispatch가 가격순 맨앞 후보에 비전 슬롯을 줬는데, 그 매물이 analyze_one의 dead체크에서
    #       탈락하면 비전이 그냥 증발 → 정작 살아있는 매물이 OCR 못 받아 스펙 '미상'이 되던 버그.
    # 수정: 분석 전에 후보 생존(판매완료/삭제)을 확인하고 본문·다중사진을 미리 확보 →
    #       살아있는 후보를 앞으로 정렬해 비전 슬롯이 live 매물에 가게 함. 받은 상세는
    #       _detail_done 으로 표시해 analyze_one 이 재fetch 없이 재사용한다.
    try:
        from concurrent.futures import ThreadPoolExecutor
        from src.tools.detail import fetch_detail

        def _probe_http(l):   # joongna/daangn — httpx(스레드 안전)라 병렬
            try:
                det = fetch_detail(l)
                if det.get("description"):
                    l["description"] = det["description"]
                if det.get("images"):
                    l["image_urls"] = det["images"]
                l["_dead" if det.get("dead") else "_detail_done"] = True
            except Exception:
                pass   # 실패 시 analyze_one 이 재시도(안전망)

        def _probe_bunjang(l):   # 번개 — Playwright(스레드 비안전 → 순차), 캐시로 보통 빠름
            try:
                from src.tools.bunjang_detail import fetch_bunjang_detail
                pid = (l.get("url") or "").rstrip("/").split("/")[-1]
                det = fetch_bunjang_detail(pid)
                if det.get("images"):
                    l["image_urls"] = det["images"]
                # 본문+구조화 스펙(램/저장/상태)을 description에 합침 → 스펙 보강 로직이 파싱
                extra = " ".join(x for x in [
                    det.get("description", ""),
                    f"램 {det['ram']}" if det.get("ram") else "",
                    f"저장 {det['ssd']}" if det.get("ssd") else "",
                    f"상태 {det['condition']}" if det.get("condition") else "",
                ] if x)
                if extra.strip():
                    l["description"] = ((l.get("description", "") or "") + " " + extra).strip()
                l["_dead" if det.get("dead") else "_detail_done"] = True
            except Exception:
                pass

        probe = listings[:MAX_ANALYZE * 3]   # 죽은 매물이 많아도 살아있는 후보를 확보하도록 넉넉히
        nonbj = [l for l in probe if l.get("platform") != "bunjang" and l.get("url")]
        bj = [l for l in probe if l.get("platform") == "bunjang" and l.get("url")]
        with ThreadPoolExecutor(max_workers=8) as ex:
            list(ex.map(_probe_http, nonbj))
        for l in bj:
            _probe_bunjang(l)
        # 죽은 건 뒤로, 나머지(생존+probe실패=안전하게 생존취급)는 앞으로. probe 밖은 그대로 뒤에.
        dead = [l for l in probe if l.get("_dead")]
        live = [l for l in probe if not l.get("_dead")]
        rest = listings[MAX_ANALYZE * 3:]
        listings = live + rest + dead
        if dead:
            print(f"[생존확인] 후보 {len(probe)}건 중 dead {len(dead)}건 후순위 → 비전 슬롯 live 우선")
    except Exception as e:
        print(f"[생존확인] 스킵: {type(e).__name__}: {e}")
    # 사진 도용/중복 탐지: 같은 이미지가 여러 매물에 쓰이는지 (사기 신호)
    try:
        from src.agents.image_dup import dup_count_map
        from src.memory.user_memory import listing_id
        dmap = dup_count_map(listings)
        for l in listings:
            l["dup_count"] = dmap.get(listing_id(l), 1)
    except Exception as e:
        print(f"[image_dup] 스킵: {type(e).__name__}")
    return {"listings": listings}


# ---- 2) 정밀분석: Send 로 후보별 병렬 팬아웃(map-reduce) ----
def dispatch_analyze(state: State) -> list:
    """후보마다 analyze_one 으로 분기(병렬). 비전은 이미지 있는 상위 N건만 켬."""
    cands = state.get("listings", [])[:MAX_ANALYZE]
    # 비맥 라인: 스펙티어 지식 1회 조회(온디맨드, 캐시) → 전 후보에 전달
    spec_note = ""
    try:
        from src.tools.spec_ingest import get_spec_note
        spec_note = get_spec_note(state.get("criteria", {}).get("keywords", ""))
    except Exception:
        pass
    # 비전 슬롯 우선배정: 사진은 있는데 제목/본문에 RAM/SSD가 없어 'OCR이 꼭 필요한' 매물 먼저,
    # 그다음 사진 있는 나머지(외관 손상 판단용). 같은 우선군 안에서는 가격순(cands 순서) 유지.
    # (예전엔 무조건 가격순 앞에서 채워, 스펙 다 적힌 싼 매물이 슬롯 먹고 정작 사진에만 스펙 있는
    #  매물은 OCR 못 받아 RAM/SSD '미상'이 되던 문제 보완)
    def _needs_spec(it):
        m = it.get("model", {}) or {}
        return (not m.get("ram")) or (not m.get("ssd"))
    with_img = [i for i, it in enumerate(cands) if it.get("image_url")]
    prio = [i for i in with_img if _needs_spec(cands[i])] + \
           [i for i in with_img if not _needs_spec(cands[i])]
    vision_idx = set(prio[:VISION_LIMIT])
    sends = []
    for i, it in enumerate(cands):
        sends.append(Send("analyze_one", {"item": it, "do_vision": i in vision_idx,
                                          "spec_note": spec_note,
                                          "query": state.get("criteria", {}).get("keywords", "")}))
    return sends


def analyze_one(state: dict) -> dict:
    """단일 매물 정밀분석 (시세/상태/사기/[비전]). 병렬 실행됨."""
    it = state["item"]
    if it.get("_dead"):   # 수집 단계에서 판매완료(번개) 감지됨 → 분석 스킵 + 추천 제외
        return {"analyzed": [{**it, "_dead": True}]}
    alll = load_clean_listings()
    # 상세 보강: 본문 + 다중 사진 (제목/썸네일 한 장만으론 부족)
    imgs = it.get("image_urls") or ([it["image_url"]] if it.get("image_url") else [])
    # collect의 생존확인 단계에서 이미 상세(본문·사진)를 확보했으면 재fetch 생략(_detail_done).
    # 못 받은(상위 후보 밖) 매물만 여기서 보강 + 판매종료 감지.
    if not it.get("_detail_done"):
        try:
            from src.tools.detail import fetch_detail
            det = fetch_detail(it)
            if det.get("dead"):   # 판매종료/삭제된 매물 → 분석 스킵 + 결과에서 제외(랭킹에서 거름)
                return {"analyzed": [{**it, "_dead": True}]}
            it["description"] = det.get("description", it.get("description", ""))
            if det.get("images"):
                imgs = det["images"]
                it["image_urls"] = imgs   # UI 갤러리에도 반영
        except Exception:
            pass
    # 안전 기본값(부분 실패 시 유지) — 한 건이 죽어도 검색 전체는 살림
    vis = None
    price = {"verdict": "판단보류", "fair_price_range": "-", "reason": "분석 일시오류(잠시 후 재시도)",
             "current_stats": None, "past_stats": None, "comparable": ""}
    cond = {"grade": "판단보류", "battery": "-", "reason": "분석 일시오류", "signals": []}
    fraud = {"risk": "주의", "score": 0, "reason": "분석 일시오류", "advice": "잠시 후 다시 시도하세요"}
    try:
        # 비전 먼저 → 상태평가가 사진 단서까지 반영 (정보부족 줄임)
        vis = assess_vision(imgs) if (state.get("do_vision") and imgs) else None
        # 스펙 보강: 제목에 없던 RAM/SSD/칩을 본문+사진OCR로 채움 → 비교군 정밀화
        try:
            from src.tools.preprocess import parse_model, model_key
            extra = (it.get("description", "") or "")
            if vis and not vis.get("error") and vis.get("specs_in_photo", "없음") != "없음":
                extra += " " + vis["specs_in_photo"]
            if extra.strip():
                m2 = parse_model(it.get("title", "") + " " + extra)
                for k, v in m2.items():
                    if v and not it.get("model", {}).get(k):   # 빠진 항목만 채움
                        it.setdefault("model", {})[k] = v
                it["model_key"] = model_key(it["model"])
        except Exception:
            pass
        price = assess_price(it, alll, spec_note=state.get("spec_note", ""), query=state.get("query", ""))
        cond = assess_condition(it, vision_hint=vis)
        # 사진 OCR 배터리(사이클/성능%)를 우선 반영 — 가장 정확한 원본값.
        # (상태 요약이 성능%를 빠뜨리고 사이클만 적는 경우가 있어, 숫자 있는 사진값으로 덮음)
        if vis and not vis.get("error"):
            bphoto = vis.get("battery_in_photo", "") or ""
            if re.search(r"\d", bphoto) and bphoto != "없음":
                cur = cond.get("battery", "") or ""
                # 사진값이 성능%를 담고 있거나, 기존 배터리값에 숫자가 없으면 사진값 사용
                if re.search(r"\d{2,3}\s*%", bphoto) or not re.search(r"\d", cur):
                    cond["battery"] = bphoto
        fraud = assess_fraud(it, alll, price_verdict=price.get("verdict", ""))
    except Exception as e:
        print(f"[analyze_one] 부분 실패(기본값 유지): {type(e).__name__}: {e}")
    return {"analyzed": [{**it, "price_eval": price, "condition": cond,
                          "fraud": fraud, "vision": vis}]}


# ---- 3) 랭킹: 내 조건 매칭 + 종합 점수 + '꼭 사야돼' 알림 ----
def rank_node(state: State) -> dict:
    crit = state.get("criteria", {})
    min_grade = _GRADE_RANK.get(crit.get("min_grade", "C"), 1)
    results = []
    for a in state.get("analyzed", []):
        if a.get("_dead"):            # 판매종료/삭제된 매물 → 결과에서 제외
            continue
        grade = a["condition"]["grade"]
        verdict = a["price_eval"]["verdict"]
        risk = a["fraud"]["risk"]
        # 조건 매칭
        ok_price = (not crit.get("max_price")) or a["price"] <= crit["max_price"]
        ok_grade = _GRADE_RANK.get(grade, 0) >= min_grade or grade == "정보부족"
        # 배터리 별도 점수 (기기별 사이클 기준)
        bat_pts, bat_note = battery_score(a["condition"].get("battery", ""),
                                          (a.get("model") or {}).get("category", "laptop"))
        # 종합 점수
        score = 0
        score += {"저렴": 40, "적정": 25, "비쌈": 5, "판단보류": 10}.get(verdict, 0)
        score += _GRADE_RANK.get(grade, 0) * 10
        score += bat_pts                                   # ← 배터리 명시 반영
        score -= {"안전": 0, "주의": 15, "위험": 60}.get(risk, 0)
        # 비전(사진) 보정
        vis = a.get("vision")
        vision_adj, vision_note = 0, ""
        if vis and not vis.get("error"):
            dl = vis.get("damage_level")
            vision_adj += {"심함": -12, "경미": -3}.get(dl, 0)
            if vis.get("is_stock_photo"):
                vision_adj -= 10
            vision_note = vis.get("note", "")
        score += vision_adj
        must_buy = (verdict == "저렴" and _GRADE_RANK.get(grade, 0) >= 3
                    and risk == "안전" and bat_pts >= 0 and vision_adj >= -3)
        results.append({**a, "match": ok_price and ok_grade, "score": score,
                        "must_buy": must_buy, "battery_note": bat_note, "battery_pts": bat_pts,
                        "vision_note": vision_note, "vision_adj": vision_adj})
    results.sort(key=lambda x: (x["match"], x["score"]), reverse=True)
    return {"results": results}


# ---- 4) 알림: 기준 통과/추천 매물 표시 (여기선 결과 정리) ----
def notify_node(state: State) -> dict:
    return {"results": state.get("results", [])}


def build_graph():
    g = StateGraph(State)
    g.add_node("collect", collect_node)
    g.add_node("analyze_one", analyze_one)
    g.add_node("rank", rank_node)
    g.add_node("notify", notify_node)
    g.add_edge(START, "collect")
    g.add_conditional_edges("collect", dispatch_analyze, ["analyze_one"])  # 병렬 팬아웃
    g.add_edge("analyze_one", "rank")   # 모든 analyze_one 완료 후 rank
    g.add_edge("rank", "notify")
    g.add_edge("notify", END)
    return g.compile(checkpointer=MemorySaver())


GRAPH = build_graph()


def run(request: str, criteria: dict | None = None, thread_id: str = "user-1") -> list[dict]:
    import uuid
    # 병렬 리듀서 누적 방지: 분석 그래프는 호출마다 고유 thread 로 격리
    # callbacks: Langfuse 트레이싱(키 있으면 전 과정 관측)
    cfg = {"configurable": {"thread_id": f"{thread_id}-{uuid.uuid4().hex[:6]}"},
           "callbacks": get_callbacks()}
    state = {"request": request, "criteria": criteria or {}}
    out = GRAPH.invoke(state, cfg)
    return out.get("results", [])   # 후보 0건이면 분석노드 미실행 → results 없음. 안전 폴백.


if __name__ == "__main__":
    req = "맥북 에어 M2 100만원 이하로 찾아줘"
    crit = {"keywords": "맥북 에어 m2", "max_price": 1_000_000, "min_grade": "B"}
    print(f"요청: {req}\n조건: {crit}\n")
    results = run(req, crit)
    print(f"분석 매물 {len(results)}건 (상위 표시):\n")
    for r in results[:5]:
        tag = "🔥꼭사야돼" if r["must_buy"] else ("✅매칭" if r["match"] else "—")
        print(f"[{tag}] {r['price']:,}원 | {r['title'][:38]} [{r['platform']}]")
        print(f"    시세:{r['price_eval']['verdict']} 상태:{r['condition']['grade']} "
              f"🔋{r['battery_note']}({r['battery_pts']:+d}) "
              f"위험:{r['fraud']['risk']}({r['fraud']['score']}) 점수:{r['score']}")
        if r.get("vision_note"):
            print(f"    📷 {r['vision_note']} ({r.get('vision_adj',0):+d})")
