"""
FastAPI 백엔드 — 오케스트레이터 엔진을 API로 노출 + watchlist 저장/스캔.
실행: uvicorn src.api.main:app --port 8500
"""
from __future__ import annotations
import sys, pathlib, json, os
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent))

from datetime import datetime
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from src.agents.orchestrator import run as run_engine
from src.config import DATA_DIR
from src.memory.user_memory import record_search, split_new, recent_searches, preferences

app = FastAPI(title="중고호구탈출 API")
WATCH_FILE = DATA_DIR / "watchlist.json"

# MCP 서버 기동 (streamable-http, 포트 8765) — 검색도구 제공
try:
    from src.mcp_integration.server import start_http_in_thread as _start_mcp
    _start_mcp()
except Exception as _e:
    print(f"[MCP] 서버 기동 실패: {_e}")

# A2A 감정 에이전트 서버 기동 (백그라운드 스레드, 포트 10030)
try:
    from src.a2a_integration.appraisal_server import start_in_thread as _start_a2a
    _start_a2a()
except Exception as _e:
    print(f"[A2A] 서버 기동 실패: {_e}")


# ---------- 모델 ----------
class SearchReq(BaseModel):
    request: str
    keywords: str = ""
    max_price: int = 0
    min_grade: str = "C"
    platforms: list[str] | None = None   # ["bunjang","daangn","joongna"] 중 선택. None=전체
    daangn_region: str = ""              # 당근 '내 동네'(동명-코드). 비면 저장된 값/기본


class WatchItem(BaseModel):
    keywords: str
    max_price: int = 0
    min_grade: str = "B"


_GRANK = {"S": 4, "A": 3, "B": 2, "C": 1, "정보부족": 0, "판단보류": 0}


def _is_good(r: dict, min_grade: str) -> bool:
    """알림 자격(품질 게이트): 시세 저렴/적정 + 사기 위험 아님(안전·주의 허용) + 상태 등급↑ + 배터리 양호.
    ('안전'만 요구하면 좋은 저가 딜이 사기'주의'로 다 걸러짐 → 위험만 제외. 비쌈·판단보류도 제외)."""
    pe, fr, cond = r.get("price_eval", {}), r.get("fraud", {}), r.get("condition", {})
    return (pe.get("verdict") in ("저렴", "적정")          # 비쌈·판단보류 제외
            and fr.get("risk") != "위험"                   # 위험만 제외(주의는 허용)
            and _GRANK.get(cond.get("grade"), 0) >= _GRANK.get(min_grade, 2)
            and r.get("battery_pts", 0) >= 0
            and r.get("match"))


# ---------- watchlist 저장(파일) — 스레드 안전 + atomic (스케줄러↔요청 경쟁 방지) ----------
from src.tools.jsonstore import load_json, save_json, _LOCK


def _load_watch() -> list[dict]:
    return load_json(WATCH_FILE, [])   # 손상 시 [] 폴백


def _save_watch(items: list[dict]):
    save_json(WATCH_FILE, items)       # atomic write


# ---------- 엔드포인트 ----------
@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/search")
def search(req: SearchReq):
    """즉석 검색 — 엔진 실행 후 분석/랭킹 결과 반환."""
    from src.memory.user_memory import get_region, set_region
    region = req.daangn_region or get_region("default") or "역삼동-6035"
    if req.daangn_region:
        set_region("default", req.daangn_region)   # 내 동네 기억
    crit = {"keywords": req.keywords or req.request,
            "max_price": req.max_price, "min_grade": req.min_grade,
            "platforms": req.platforms, "daangn_region": region}
    results = run_engine(req.request, crit, thread_id="adhoc")
    # 장기 메모리: 검색 이력/선호 학습 + 본 매물 기록
    record_search("default", req.keywords or req.request, crit, results, datetime.now().isoformat())
    return {"count": len(results), "results": results}


class RegionReq(BaseModel):
    region: str


@app.get("/api/region")
def get_my_region():
    from src.memory.user_memory import get_region
    return {"region": get_region("default") or "역삼동-6035"}


@app.get("/api/region/search")
def region_search(keyword: str):
    """동네 이름 → 정식 코드 후보 목록 (당근 공식 지역검색 API)."""
    from src.tools.region import search_regions
    return {"results": search_regions(keyword)}


@app.post("/api/region")
def set_my_region(req: RegionReq):
    """당근 '내 동네' 저장. 콤마구분 다중 동네 가능. URL이면 in= 값 추출."""
    import re, urllib.parse
    parts = [p.strip() for p in (req.region or "").split(",") if p.strip()]
    codes = []
    for raw in parts:
        m = re.search(r"[?&]in=([^&]+)", raw)
        codes.append(urllib.parse.unquote(m.group(1) if m else raw))
    region = ",".join(dict.fromkeys(codes))   # 중복 제거, 순서 유지
    from src.memory.user_memory import set_region
    set_region("default", region)
    return {"region": region}


@app.get("/api/memory")
def get_user_memory():
    """최근 검색 + 학습된 선호 (UI 표시용)."""
    return {"recent": recent_searches("default"), "preferences": preferences("default")}


class AppraiseReq(BaseModel):
    title: str
    price: int = 0
    platform: str = ""
    analysis: dict = {}   # 카드에서 이미 분석한 결과(배터리/상태/시세/비전) — 일관성 위해 전달


class ParseReq(BaseModel):
    text: str


@app.post("/api/parse")
def parse(req: ParseReq):
    """자연어 요청 → 검색 조건(키워드/가격/등급) 자동 추출 (검색 시 변환·표시용)."""
    from src.agents.intent import parse_request
    return parse_request(req.text)


@app.post("/api/appraise")
def appraise(req: AppraiseReq):
    """A2A 정밀감정 — 감정 에이전트(별도 A2A 서버)에게 자문 요청."""
    from src.a2a_integration.client import appraise_via_a2a
    text = appraise_via_a2a({"title": req.title, "price": req.price,
                             "platform": req.platform, "analysis": req.analysis})
    return {"appraisal": text}


@app.get("/api/watchlist")
def list_watch():
    return _load_watch()


@app.post("/api/watchlist")
def add_watch(item: WatchItem):
    with _LOCK:   # read-modify-write 원자화 (스케줄러 스캔과 경쟁 방지)
        items = _load_watch()
        new = item.model_dump()
        new["id"] = (max([w["id"] for w in items], default=0) + 1)
        items.append(new)
        _save_watch(items)
    return new


@app.delete("/api/watchlist/{wid}")
def del_watch(wid: int):
    with _LOCK:
        items = [w for w in _load_watch() if w["id"] != wid]
        _save_watch(items)
    return {"deleted": wid}


def _scan_one(wid: int) -> dict:
    """관심조건 1건 스캔 → 품질게이트 통과 매물을 3단계(역대급/새것/이미본)로 분류."""
    items = _load_watch()
    item = next((w for w in items if w["id"] == wid), None)
    if not item:
        raise HTTPException(404, "watch item not found")
    from src.memory.user_memory import get_region, listing_id
    region = get_region("default") or "역삼동-6035"           # 내 동네 반영(버그 수정)
    crit = {"keywords": item["keywords"], "max_price": item.get("max_price", 0),
            "min_grade": item.get("min_grade", "B"), "daangn_region": region}
    # 찾은 '좋은 매물'을 기억(good_cache: {url: 결과}) → 매 스캔마다 살아있는 '이미 본' + NEW + 💸 + 🚫(사라짐)
    gc_raw = item.get("good_cache", {})
    gc = dict(gc_raw) if isinstance(gc_raw, dict) else {}
    watch_seen = set(gc.keys())                              # 이미 본(좋은) url
    first_scan = not item.get("scanned_once")
    live_urls = None    # 현재 살아있는(수집+판매가능) url 집합 — liveness 판정용. None=판정불가(수집실패/고정모드)
    # 매번 플랫폼을 새로 긁어 캐시에 병합.
    #  - 첫 스캔(기준선): 재정렬 X → 검색과 동일하게 '좋은 매물'이 상위 분석에 포함되게.
    #  - 2차+ 스캔: '아직 안 본 신규'를 맨 앞에 우선배치 → 상위 N건 분석에 신규 반드시 포함(감지).
    try:
        from src.tools.collectors import collect_all
        from src.tools.preprocess import clean_listings, title_matches, is_available
        live = [] if os.getenv("DEMO_FREEZE", "0") == "1" else collect_all([item["keywords"]], daangn_region=region)
        if live:
            kw = item["keywords"]
            # 현재 살아있는 매물(판매가능) url — 기억해둔 매물이 사라졌는지(삭제/판매완료) 판정용
            live_urls = {listing_id(l) for l in clean_listings(live)
                         if title_matches(l.get("title", ""), kw) and is_available(l)}
            cp = DATA_DIR / "listings_cache.json"
            with _LOCK:
                ex = load_json(cp, [])
                key = {(x.get("platform"), x.get("title"), x.get("price")) for x in live}
                rest = [x for x in ex if (x.get("platform"), x.get("title"), x.get("price")) not in key]
                if first_scan:
                    save_json(cp, rest + live)            # 기존(좋은 매물) 순서 유지 + 신규는 뒤에 보관
                    print(f"[watch {wid}] 기준선 수집 {len(live)}건", flush=True)
                else:
                    fresh_new = [l for l in clean_listings(live)
                                 if title_matches(l.get("title", ""), kw) and is_available(l)
                                 and listing_id(l) not in watch_seen]
                    others = [x for x in live if listing_id(x) not in {listing_id(n) for n in fresh_new}]
                    save_json(cp, fresh_new + others + rest)   # 신규 우선
                    print(f"[watch {wid}] 신규수집 {len(live)}건 (미열람 {len(fresh_new)}건 우선)", flush=True)
    except Exception as e:
        print(f"[watch {wid}] 신규수집 스킵: {type(e).__name__}: {e}", flush=True)
    req = f"{item['keywords']} {item.get('max_price') or ''}원 이하 좋은 매물"
    results = run_engine(req, crit, thread_id=f"watch-{wid}")
    # 1) 품질 게이트: 이번 스캔에서 찾은 '진짜 살 만한' 것 (비쌈/위험/하자 제외)
    good_now = [r for r in results if _is_good(r, item.get("min_grade", "B"))]
    prev_best_score = item.get("best_score")
    prev_best_price = item.get("best_price")
    # 2) good_cache 병합 → NEW / 💸 가격인하 판정 (찾은 좋은 매물은 기억해서 누적)
    new, drop = [], []
    for r in good_now:
        u = listing_id(r)
        existed = u in gc
        prev_price = (gc.get(u) or {}).get("price")
        gc[u] = r                                  # 최신 결과로 갱신/추가
        if not existed:
            if not first_scan:
                new.append(r)
        elif prev_price and r.get("price") and r["price"] < prev_price and not first_scan:
            r["_prev_price"] = prev_price
            drop.append(r)
    # 3) liveness: 현재 매물에 없는(삭제/판매완료) 기억 매물 → good_cache에서 제거 + 🚫 구매불가 알림
    gone = []
    if live_urls is not None:
        for u in list(gc):
            if u not in live_urls:
                g = gc.pop(u) or {}
                g["_gone"] = True
                gone.append(g)
    # 4) 표시 분류: 이미 본 = good_cache 중 이번 NEW/💸 아닌 살아있는 매물 (빠짐없이 누적 표시)
    new_urls = {listing_id(r) for r in new}
    drop_urls = {listing_id(r) for r in drop}
    seen = [v for u, v in gc.items() if u not in new_urls and u not in drop_urls]
    good = list(gc.values())                       # 현재 살아있는 좋은 매물 전체
    # 5) 역대급(🔥) — 신규 중 역대 최저가/최고점 갱신
    highlight, base = [], []
    for r in new:
        record = ((prev_best_score is not None and r.get("score", 0) > prev_best_score)
                  or (prev_best_price and r.get("price") and r["price"] < prev_best_price))
        (highlight if record else base).append(r)
    # 6) 역대 기록 갱신
    new_best_score = max([s for s in [prev_best_score] if s is not None] + [r.get("score", 0) for r in good]) \
        if (good or prev_best_score is not None) else None
    prices = [r["price"] for r in good if r.get("price")]
    new_best_price = min([p for p in [prev_best_price] if p] + prices) if (prices or prev_best_price) else None
    with _LOCK:
        cur = _load_watch()
        tgt = next((w for w in cur if w["id"] == wid), None)
        if tgt is not None:   # 스캔 도중 삭제됐으면 저장 안 함
            tgt["best_score"], tgt["best_price"] = new_best_score, new_best_price
            tgt["good_cache"], tgt["scanned_once"] = gc, True
            _save_watch(cur)
            item = tgt
    # 주의: 관심목록 스캔(특히 5분 자동스캔)은 record_search 호출 안 함
    #  → '자주 찾는 키워드/최근 검색'은 사용자가 직접 검색한 것만 집계.
    return {"watch": item, "first_scan": first_scan,
            "alerts_highlight": highlight, "alerts_new": base,
            "alerts_drop": drop, "alerts_gone": gone, "alerts_seen": seen,
            "scanned": len(results), "good": len(good)}


@app.post("/api/watchlist/{wid}/scan")
def scan_watch(wid: int):
    out = _scan_one(wid)
    _push_notifs_from([out])          # 알림 저장소에도 누적
    return out


@app.post("/api/watchlist/scan_all")
def scan_all():
    """모든 관심조건 일괄 스캔. watch별 try — 한 건 실패가 전체를 막지 않게(부분 성공)."""
    results = []
    for w in _load_watch():
        try:
            results.append(_scan_one(w["id"]))
        except Exception as e:
            print(f"[scan_all] watch {w.get('id')} 실패: {type(e).__name__}: {e}")
    _push_notifs_from(results)         # 알림 저장소에도 누적
    return {"results": results}


# ---------- 알림(notifications) + 백그라운드 자동 스캔 스케줄러 ----------
NOTIF_FILE = DATA_DIR / "notifications.json"
AUTOSCAN_FILE = DATA_DIR / "autoscan.json"


def _load_notifs() -> list[dict]:
    return load_json(NOTIF_FILE, [])   # 손상 시 [] 폴백


def _push_notifs_from(results: list[dict]) -> int:
    """scan 결과의 🔥역대급/🔔새것을 알림 저장소에 누적(중복 제거). 락으로 원자화."""
    added = 0
    with _LOCK:
        notes = _load_notifs()
        seen = {(n["r"].get("url"), n["r"].get("price")) for n in notes}
        for o in results:
            # 기준선(첫 스캔)에서 찾은 좋은 매물도 알림에 띄움 → 등록 즉시 "🔔 N건" (예전 동작 복구)
            tiers = [("🔥", "alerts_highlight"), ("💸", "alerts_drop"),
                     ("🚫", "alerts_gone"), ("🔔", "alerts_new")]
            if o.get("first_scan"):
                tiers.append(("🔔", "alerts_seen"))
            for tier, key in tiers:
                for r in o.get(key, []) or []:
                    k = (r.get("url"), r.get("price"))
                    if k not in seen:
                        notes.insert(0, {"tier": tier, "r": r,
                                         "watch": o.get("watch", {}).get("keywords", ""),
                                         "ts": datetime.now().isoformat()})
                        seen.add(k)
                        added += 1
        save_json(NOTIF_FILE, notes[:40])
    return added


@app.get("/api/notifications")
def get_notifs():
    return {"notifications": _load_notifs()}


@app.post("/api/notifications/clear")
def clear_notifs():
    save_json(NOTIF_FILE, [])
    return {"ok": True}


class AutoScanReq(BaseModel):
    on: bool


@app.get("/api/autoscan")
def get_autoscan():
    return {"on": bool(load_json(AUTOSCAN_FILE, {}).get("on", False))}


@app.post("/api/autoscan")
def set_autoscan(req: AutoScanReq):
    save_json(AUTOSCAN_FILE, {"on": req.on})
    return {"on": req.on}


SCAN_INTERVAL = int(os.getenv("SCAN_INTERVAL", "300"))


def _scheduler_loop():
    """백그라운드: 자동스캔 ON이면 주기적으로 전체 스캔 → 알림 누적. (UI는 멈추지 않음)"""
    import time
    while True:
        time.sleep(SCAN_INTERVAL)
        try:
            on = bool(load_json(AUTOSCAN_FILE, {}).get("on", False))
            print(f"[scheduler] 틱 (autoscan={on})", flush=True)
            if not on:
                continue
            results = []
            for w in _load_watch():        # watch별 try — 한 건 실패가 전체 스캔 막지 않게
                try:
                    results.append(_scan_one(w["id"]))
                except Exception as we:
                    print(f"[scheduler] watch {w.get('id')} 스캔 실패: {type(we).__name__}: {we}", flush=True)
            n = _push_notifs_from(results)
            print(f"[scheduler] 자동스캔 완료: 새 알림 {n}건", flush=True)
        except Exception as e:
            print(f"[scheduler] 오류: {type(e).__name__}: {e}", flush=True)


try:
    import threading as _th
    _th.Thread(target=_scheduler_loop, daemon=True).start()
    print(f"[scheduler] 자동 스캔 스케줄러 시작 (주기 {SCAN_INTERVAL}s)", flush=True)
except Exception as _e:
    print(f"[scheduler] 시작 실패: {_e}", flush=True)
