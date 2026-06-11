"""
플랫폼별 중고 매물 수집기 (번개장터 / 당근마켓 / 중고나라).

설계 원칙: 플랫폼 하나가 깨져도 나머지는 동작 (try/except per platform).
실시간 수집 결과는 정규화 스키마로 통일 후 data/listings_cache.json 에 저장 →
이후 에이전트/RAG 는 캐시를 기본으로 사용 (네트워크/사이트 변경에도 데모가 안 빠그라짐).

정규화 스키마(dict):
  platform, title, price(int), url, location, fetched_query
"""
from __future__ import annotations
import json
import re
import time
import httpx

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36")
TIMEOUT = httpx.Timeout(15.0)


def _norm(platform, title, price, url="", location="", query="",
          image_url="", status="", free_shipping=None, description="", image_urls=None):
    return {
        "platform": platform,
        "title": (title or "").strip(),
        "price": int(price) if price else 0,
        "url": url,
        "location": location,
        "fetched_query": query,
        "image_url": image_url,
        "image_urls": image_urls or ([image_url] if image_url else []),  # 다중 사진(비전용)
        "status": status,            # available/reserved/soldout
        "free_shipping": free_shipping,
        "description": (description or "").strip(),  # 본문(당근=JSON-LD, 그 외=상세에서 보강)
    }


def collect_bunjang(query: str, n: int = 100) -> list[dict]:
    """번개장터 — 비공식 검색 API (전국)."""
    out = []
    try:
        r = httpx.get(
            "https://api.bunjang.co.kr/api/1/find_v2.json",
            params={"q": query, "order": "score", "page": 0, "n": n, "stat_device": "w"},
            headers={"User-Agent": UA}, timeout=TIMEOUT,
        )
        for it in r.json().get("list", []):
            pid = it.get("pid")
            tmpl = it.get("product_image", "") or ""
            # 번개는 사진마다 타임스탬프가 달라 cnt만 바꾸면 404 → 썸네일(cnt=1) 1장만 신뢰
            img = tmpl.replace("{cnt}", "1").replace("{res}", "640")
            status = "available" if it.get("status") in (0, "0", None, "") else "reserved"
            out.append(_norm(
                "bunjang", it.get("name"), it.get("price"),
                url=f"https://m.bunjang.co.kr/products/{pid}" if pid else "",
                location=it.get("location", ""), query=query,
                image_url=img, status=status,
                free_shipping=it.get("free_shipping"),
            ))
    except Exception as e:
        print(f"[bunjang] 수집 실패: {type(e).__name__}: {e}")
    return out


def collect_daangn(query: str, region: str = "역삼동-6035") -> list[dict]:
    """당근마켓 — 웹페이지의 JSON-LD(ItemList) 파싱 (이미지/상태/링크 포함, 지역 기반)."""
    out = []
    try:
        r = httpx.get(
            f"https://www.daangn.com/kr/buy-sell/",
            params={"in": region, "search": query},
            headers={"User-Agent": UA}, timeout=TIMEOUT, follow_redirects=True,
        )
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', r.text, re.S)
        for b in blocks:
            try:
                d = json.loads(b)
            except Exception:
                continue
            for el in (d.get("itemListElement") or []):
                it = el.get("item") or el
                offers = it.get("offers", {}) or {}
                price = int(float(offers.get("price", 0) or 0))
                avail = offers.get("availability", "")
                # 명시적 품절(OutOfStock/SoldOut)만 soldout. 필드 없음/InStock = available
                # (당근 JSON-LD에 availability가 빠진 활성 매물이 많아, 없으면 soldout 처리하던 버그 수정)
                status = "soldout" if ("OutOfStock" in avail or "SoldOut" in avail) else "available"
                out.append(_norm("daangn", it.get("name"), price,
                                 url=it.get("url", ""), location=region, query=query,
                                 image_url=it.get("image", ""), status=status,
                                 description=it.get("description", "")))
    except Exception as e:
        print(f"[daangn] 수집 실패: {type(e).__name__}: {e}")
    return out


_JN_ITEM = re.compile(
    r'\{"seq":(\d+),"productPositionNo":\d+,"platformType":\d+,"price":(\d+),'
    r'"parcelFee":\d+,"url":"([^"]+)","title":"([^"]+)","state":(\d+)')


def collect_joongna(query: str) -> list[dict]:
    """중고나라 — web.joongna.com RSC 의 items 배열 파싱 (이미지/상태/링크 포함, 전국)."""
    out = []
    try:
        r = httpx.get(
            f"https://web.joongna.com/search/{query}",
            headers={"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"},
            timeout=TIMEOUT, follow_redirects=True,
        )
        u = r.text.replace('\\"', '"').replace('\\\\', '\\')  # RSC 언이스케이프
        for seq, price, img, title, state in _JN_ITEM.findall(u):
            img = img.replace("\\u0026", "&").split("?")[0]  # 원본 이미지
            title = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), title)  # 유니코드 이스케이프 복원
            status = "available" if state == "0" else "soldout"
            out.append(_norm("joongna", title, price,
                             url=f"https://web.joongna.com/product/{seq}",
                             query=query, image_url=img, status=status))
    except Exception as e:
        print(f"[joongna] 수집 실패: {type(e).__name__}: {e}")
    return out


def collect_all(queries: list[str], daangn_region: str = "역삼동-6035") -> list[dict]:
    """여러 품목 검색어 × 3개 플랫폼 수집 후 중복 제거. daangn_region 은 콤마구분 다중 동네 가능."""
    regions = [r.strip() for r in str(daangn_region).split(",") if r.strip()] or ["역삼동-6035"]
    items = []
    for q in queries:
        items += collect_bunjang(q)
        for reg in regions:                       # 여러 동네 각각 수집(근처 동네 포함 효과)
            items += collect_daangn(q, region=reg)
        items += collect_joongna(q)
        time.sleep(0.3)
    # 중복 제거 (플랫폼+제목+가격)
    seen, uniq = set(), []
    for it in items:
        key = (it["platform"], it["title"], it["price"])
        if key in seen or it["price"] <= 0 or not it["title"]:
            continue
        seen.add(key); uniq.append(it)
    return uniq


if __name__ == "__main__":
    import pathlib
    queries = ["맥북 에어", "맥북 프로"]
    print(f"수집 시작: {queries}")
    data = collect_all(queries)

    by_plat = {}
    for it in data:
        by_plat[it["platform"]] = by_plat.get(it["platform"], 0) + 1
    print("플랫폼별 수집:", by_plat, "| 총", len(data), "건")

    out_path = pathlib.Path(__file__).resolve().parent.parent.parent / "data" / "listings_cache.json"
    out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print("저장:", out_path)

    print("\n=== 샘플 6건 ===")
    for it in data[:6]:
        print(f"  [{it['platform']:7}] {it['price']:>10,}원  {it['title'][:40]}")
