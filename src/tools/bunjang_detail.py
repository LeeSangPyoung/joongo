"""
번개장터 상세 이미지 — API/웹이 잠겨있어(토큰 필요) 헤드리스 브라우저(Playwright)로 렌더링해
실제 매물 사진 전체를 추출. 느리고 무거워서 파일 캐시(data/bunjang_detail.json) + 분석 대상에만 사용.
"""
from __future__ import annotations
import re, json
from src.config import DATA_DIR

CACHE_FILE = DATA_DIR / "bunjang_detail.json"
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0) AppleWebKit/605.1.15 Mobile Safari/604.1"


def _load() -> dict:
    return json.loads(CACHE_FILE.read_text(encoding="utf-8")) if CACHE_FILE.exists() else {}


def _save(d: dict):
    CACHE_FILE.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")


def _spec(html: str, label: str) -> str:
    m = re.search(label + r"</span></dt><dd>.*?>([^<]{1,25})</span>", html)
    return m.group(1).strip() if m else ""


def fetch_bunjang_detail(pid: str, max_images: int = 12) -> dict:
    """번개 매물 상세(Playwright 렌더) → {images, ram, ssd, condition, description}. 캐시."""
    out = {"images": [], "ram": "", "ssd": "", "condition": "", "description": "", "dead": False}
    if not pid:
        return out
    cache = _load()
    if isinstance(cache.get(pid), dict):
        return cache[pid]
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True)
            pg = b.new_page(user_agent=UA)
            pg.goto(f"https://m.bunjang.co.kr/products/{pid}", wait_until="domcontentloaded", timeout=20000)
            pg.wait_for_timeout(2500)
            html = pg.content()
            # 판매완료 감지: '판매완료' 오버레이가 '메인 상품 이미지' 영역 안에 있으면 sold
            # (하단 추천상품의 판매완료 배지와 위치로 구분 → 오탐 방지)
            try:
                mi = pg.locator(f'img[src*="{pid}_1_"]').first
                mb = mi.bounding_box() if mi.count() else None
                if mb:
                    loc = pg.locator("text=/판매\\s*완료|거래\\s*완료/")
                    for i in range(loc.count()):
                        bb = loc.nth(i).bounding_box()
                        if bb and mb["y"] <= bb["y"] <= mb["y"] + mb["height"]:
                            out["dead"] = True
                            break
            except Exception:
                pass
            b.close()
        out["images"] = sorted(set(re.findall(
            rf'https://media\.bunjang\.co\.kr/product/{pid}_\d+_\d+_w\d+\.\w+', html)))[:max_images]
        out["ram"] = _spec(html, "램 용량")           # 8GB
        out["ssd"] = _spec(html, "저장용량")           # 256GB
        out["condition"] = _spec(html, "상품상태")      # 사용감 없음
        # 본문: 번개는 line-clamp 컴포넌트(style에 --max-lines)에 설명 텍스트를 담음
        m = re.search(r'--max-lines:\s*\d+;?\s*">([^<]{10,800})</', html)
        if not m:   # 폴백: 판매문구 휴리스틱
            m = re.search(r'([^<>]{10,250}(?:판매합니다|드립니다|팝니다|판매해요|팔아요)[^<>]{0,250})', html)
        if m:
            out["description"] = m.group(1).strip().replace("\\n", " ")[:400]
    except Exception as e:
        print(f"[bunjang_detail] {pid} 렌더 실패: {type(e).__name__}")
    cache[pid] = out
    _save(cache)
    return out


def fetch_bunjang_images(pid: str, max_images: int = 8) -> list[str]:
    """하위호환 — 이미지 목록만."""
    v = _load().get(pid)
    if isinstance(v, list):     # 구버전 캐시(리스트)
        return v[:max_images]
    return fetch_bunjang_detail(pid, max_images).get("images", [])


if __name__ == "__main__":
    d = fetch_bunjang_detail("411197435")
    print(f"이미지 {len(d['images'])}장 | 램 {d['ram']} | 저장 {d['ssd']} | 상태 {d['condition']}")
    print("본문:", d["description"][:120])
