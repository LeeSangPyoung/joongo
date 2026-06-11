"""
매물 상세(본문) 보강 — 분석 대상 매물의 상세페이지에서 설명 본문을 가져옴.
제목만으로 '정보부족' 되던 상태평가를 본문(배터리/파손/구성품 등)으로 보강.
- 당근: 수집 시 JSON-LD description 이미 있음 → 그대로 사용
- 중고나라: 상세페이지(web.joongna.com/product/{seq}) 의 description fetch
- 번개: 상세 API 인증 필요(401) → 제목만 (graceful)
"""
from __future__ import annotations
import re
import httpx

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"


def _unesc(s: str) -> str:
    return re.sub(r"\\u([0-9a-fA-F]{4})", lambda x: chr(int(x.group(1), 16)), s)


_DEAD_MARKERS = ("판매되지 않", "더 이상 판매", "삭제된 상품", "존재하지 않는 상품")


def fetch_detail(listing: dict) -> dict:
    """매물 상세 → {description, images, dead}. 상세페이지에서 본문·사진 확보 + 판매종료/삭제 감지."""
    desc = listing.get("description", "") or ""
    images = list(listing.get("image_urls") or ([listing["image_url"]] if listing.get("image_url") else []))
    url = listing.get("url", "")
    plat = listing.get("platform")
    dead = False
    try:
        if plat == "joongna" and "/product/" in url:
            h = httpx.get(url, headers={"User-Agent": UA, "Accept-Language": "ko"},
                          timeout=10, follow_redirects=True).text
            if any(m in h for m in _DEAD_MARKERS):
                return {"description": desc, "images": images[:12], "dead": True}  # 판매종료/삭제
            u = h.replace('\\"', '"')
            if not desc:
                m = re.search(r'"description"\s*:\s*"([^"]{10,800})"', u)
                if m:
                    desc = _unesc(m.group(1))
            # 중고나라 사진 2종 패턴 모두 수집: /media/*.jpg(상품) + /cafe-article-data/*(카페글, 확장자 없음)
            imgs = re.findall(r'https://img2\.joongna\.com/(?:media|cafe-article-data)/[^"\\?\s]+', u)
            imgs = list(dict.fromkeys(i.split("?")[0] for i in imgs))
            if imgs:
                images = imgs
        elif plat == "daangn" and url.startswith("http"):
            # 당근 상세: cloudfront /article/.../{hash}_{N}.webp (서브도메인 무관, _N=사진번호)
            h = httpx.get(url, headers={"User-Agent": UA, "Accept-Language": "ko"},
                          timeout=10, follow_redirects=True).text
            imgs = re.findall(
                r'https://[a-z0-9]+\.cloudfront\.net/origin/article/\d+/[0-9a-f]+_\d+\.webp', h)
            imgs = list(dict.fromkeys(imgs))
            if imgs:
                images = imgs
        # 번개: image_urls 에 이미 다중(템플릿) 있음.
    except Exception:
        pass
    return {"description": desc, "images": images[:12], "dead": dead}   # 배터리 스크린샷이 뒤쪽일 수 있어 넉넉히


def fetch_description(listing: dict) -> str:
    """하위호환 래퍼 — 본문만."""
    return fetch_detail(listing)["description"]


if __name__ == "__main__":
    import json, pathlib
    d = json.loads(pathlib.Path(__file__).resolve().parent.parent.parent.joinpath("data/listings_cache.json").read_text())
    for plat in ["joongna", "daangn"]:
        s = next(x for x in d if x["platform"] == plat and x.get("url"))
        desc = fetch_description(s)
        print(f"\n[{plat}] {s['title'][:30]}\n  본문: {desc[:160] or '(없음)'}")
