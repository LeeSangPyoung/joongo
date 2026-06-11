"""
사진 도용/중복 탐지 (사기탐지 에이전트 보조).
매물 이미지의 perceptual hash(pHash)를 계산·캐시하고, 같은 사진이 여러 매물에 쓰이면
'도용 의심' 신호로 사용. (스캠은 같은 제품컷을 여러 글에 재사용하는 경우가 많음)

- pHash 캐시: data/image_hashes.json  { image_url: phash }
- build_index(): 캐시 매물 전체 이미지 해시 (1회, 스레드 병렬)
- dup_count_map(listings): listing별 '같은 해시 매물 수' (>=2면 도용 의심)
"""
from __future__ import annotations
import sys, pathlib, json, io
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent))

import httpx
from src.config import DATA_DIR
from src.memory.user_memory import listing_id

HASH_FILE = DATA_DIR / "image_hashes.json"
UA = "Mozilla/5.0"


def _load_hashes() -> dict:
    return json.loads(HASH_FILE.read_text(encoding="utf-8")) if HASH_FILE.exists() else {}


def _save_hashes(d: dict):
    HASH_FILE.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")


def phash_of_url(url: str, cache: dict | None = None) -> str | None:
    """이미지 URL의 pHash 문자열. 실패 시 None. cache 주면 재사용/갱신."""
    if cache is not None and url in cache:
        return cache[url]
    try:
        import imagehash
        from PIL import Image
        r = httpx.get(url, headers={"User-Agent": UA}, timeout=10, follow_redirects=True)
        img = Image.open(io.BytesIO(r.content)).convert("RGB")
        h = str(imagehash.phash(img))
        if cache is not None:
            cache[url] = h
        return h
    except Exception:
        if cache is not None:
            cache[url] = ""  # 실패 표시(재시도 방지)
        return None


def build_index(max_workers: int = 12):
    """캐시 매물 전체 이미지의 pHash 빌드(증분, 스레드 병렬)."""
    from concurrent.futures import ThreadPoolExecutor
    listings = json.loads((DATA_DIR / "listings_cache.json").read_text(encoding="utf-8"))
    urls = sorted({it["image_url"] for it in listings if it.get("image_url")})
    cache = _load_hashes()
    todo = [u for u in urls if u not in cache]
    print(f"이미지 {len(urls)}개 중 신규 {len(todo)}개 해시 계산...")

    def _job(u):
        return u, phash_of_url(u)
    done = 0
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        for u, h in ex.map(_job, todo):
            cache[u] = h or ""
            done += 1
            if done % 100 == 0:
                print(f"  ...{done}/{len(todo)}")
    _save_hashes(cache)
    # 중복 그룹 통계
    from collections import Counter
    valid = [h for h in cache.values() if h]
    c = Counter(valid)
    dups = {h: n for h, n in c.items() if n >= 2}
    print(f"✅ 해시 {len(cache)}개 저장. 중복 사진 그룹(2건+): {len(dups)}개")


def dup_count_map(listings: list[dict]) -> dict:
    """listing_id → 같은 이미지 해시를 쓰는 (서로 다른) 매물 수. 전체 캐시 기준."""
    hashes = _load_hashes()
    if not hashes:
        return {}
    # 전체 캐시에서 해시별 매물수 집계
    all_listings = json.loads((DATA_DIR / "listings_cache.json").read_text(encoding="utf-8"))
    from collections import defaultdict
    by_hash = defaultdict(set)
    for it in all_listings:
        h = hashes.get(it.get("image_url", ""))
        if h:
            by_hash[h].add(listing_id(it))
    out = {}
    for it in listings:
        h = hashes.get(it.get("image_url", ""))
        out[listing_id(it)] = len(by_hash.get(h, set())) if h else 1
    return out


if __name__ == "__main__":
    build_index()
