"""
당근 지역 변환기 — 동네 '이름' → 정식 코드(동명-id).
당근 공식 지역검색 API 사용: /kr/api/v1/regions/keyword
동명만 입력하면 잘못된 동네로 가던 문제 해결 (사용자가 후보 중 선택).
"""
from __future__ import annotations
import httpx

_URL = "https://www.daangn.com/kr/api/v1/regions/keyword"
_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120 Safari/537.36"


def search_regions(keyword: str) -> list[dict]:
    """동네 이름 → [{label, code}] 후보 목록. 'code'는 당근 in= 파라미터(동명-id)."""
    keyword = (keyword or "").strip()
    if not keyword:
        return []
    # URL을 붙여넣은 경우 in= 값(동명-코드) 추출 — 이미 코드면 그대로
    import re, urllib.parse
    m = re.search(r"[?&]in=([^&]+)", keyword)
    if m:
        code = urllib.parse.unquote(m.group(1))
        return [{"label": code.split("-")[0], "code": code}]
    if re.match(r"^[가-힣A-Za-z0-9]+-\d{3,6}$", keyword):   # 이미 '동명-코드'
        return [{"label": keyword.split("-")[0], "code": keyword}]
    try:
        r = httpx.get(_URL, params={"keyword": keyword},
                      headers={"User-Agent": _UA, "Accept": "application/json"}, timeout=8)
        locs = r.json().get("locations", [])
        out = []
        for l in locs:
            name3 = l.get("name3") or l.get("name") or keyword
            out.append({
                "label": " ".join(x for x in [l.get("name1"), l.get("name2"), name3] if x),
                "code": f"{name3}-{l.get('id')}",
            })
        return out
    except Exception as e:
        print(f"[region] 검색 실패: {type(e).__name__}")
        return []


if __name__ == "__main__":
    for kw in ["구미동", "역삼동", "보정동"]:
        print(kw, "→", search_regions(kw))
