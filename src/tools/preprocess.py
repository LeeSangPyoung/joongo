"""
매물 전처리 — 구매글(매입) 제거 + 모델 속성 파싱 + 이상치 제거.
시세 분석/평가 전에 데이터 정제. (순수 규칙 기반, 빠름)
"""
from __future__ import annotations
import re

# 구매글/교환글(파는 게 아닌 글) 신호 — 판매 아님
# (구합니다/구합니당, 구해요/구해용 등 구어체 종결 변형 + '구함' 포함. _SELLING 동시매칭이면 판매글로 봄)
_BUYING = re.compile(r"(삽니다|삽니당|매입|구매|구해[요용]|구합니[다당]|구함|급구|최고가|사요|사고\s*싶|교환|맞교환|바꿔요|바꾸실|바꿉니다)")
# 판매글 보강 신호 (있으면 구매글 오탐 방지)
_SELLING = re.compile(r"(팝니다|판매|팔아요|팔아|양도|넘김|처분)")

# 결함/고장 신호 — 있으면 상태 C급 강등 + 추천 제외 (부품용·고장·파손·침수·잠금 등)
_DEFECT = re.compile(
    r"부품용|부품\s*수리|수리\s*용|고장|먹통|수리\s*필요|수리\s*요망|침수|켜지지\s*않|안\s*켜|"
    r"작동\s*안|미작동|액정\s*깨|액정\s*파손|화면\s*깨|액정\s*불량|메인보드\s*(?:수리|문제|이상)|"
    r"벽돌|잠금\s*폰|계정\s*잠|아이클라우드\s*잠|활성화\s*잠|배터리\s*수리\s*권장")
_DEFECT_NEG = re.compile(r"(없|무파손|무흠|아닙|아님|정상|이상\s*무|클린|x|X)")


def is_defective(text: str) -> bool:
    """부품용/고장 등 결함 매물? (결함어 뒤 부정어면 제외 — '액정 깨짐 없음', '침수 및 수리 이력 없음')."""
    t = text or ""
    m = _DEFECT.search(t)
    if not m:
        return False
    # 결함어 직후 16글자 내 부정어('없음/이력 없음/정상/무파손')면 깨끗 → 결함 아님
    return not _DEFECT_NEG.search(t[m.end():m.end() + 16])


def is_buying_post(title: str) -> bool:
    t = title or ""
    if _BUYING.search(t) and not _SELLING.search(t):
        return True
    return False


# 액세서리(본체 아님) — 도킹/케이스/충전기/파우치/필름/거치대 등. 기기 검색결과·시세에서 제외.
_ACCESSORY = re.compile(
    r"도킹|도크|dock|허브|hub|멀티\s*포트|멀티포트|컨버터|젠더|"
    r"케이스|파우치|슬리브|브리프케이스|키스킨|키보드\s*커버|"
    r"보호\s*필름|강화\s*유리|액정\s*보호|액정\s*필름|"
    r"거치대|받침대|노트북\s*스탠드|쿨링\s*패드|쿨링패드|쿨러|"
    r"충전기|충전\s*케이블|어댑터|아답터|c\s*타입|"
    r"(?<![가-힣])독(?![가-힣])")
# 본체 판매 신호(스펙/상태) — 있으면 '액세서리 포함 번들'인 진짜 기기로 봄(오탐 방지)
_DEVICE_SPEC = re.compile(r"\d+\s*gb|\d+\s*g(?![a-z])|\dtb|사이클|배터리|풀박|애케플|cycle|램\s*\d|기가|기스")
# 칩/모델 '범위·목록'(M2-M5, M2,M3) = 여러 기종 호환 액세서리 (본체는 단일 칩) — 양쪽 m 필수(m2/256 오탐 방지)
_CHIPRANGE = re.compile(r"m\s*[1-5]\s*[-~/,]\s*m\s*[1-5]")


def is_accessory(title: str, price: int = 0) -> bool:
    """노트북/기기 '본체'가 아닌 액세서리 매물? (검색결과·비교군에서 제외)
    ① 칩범위표기(M2-M5 등 호환) → 액세서리. ② 액세서리 품목어 + 본체스펙 없음 + 저가 → 액세서리.
    (본체 스펙이 있거나 가격이 본체급이면 '충전기 포함' 같은 번들로 보고 유지)."""
    t = (title or "").lower()
    if _CHIPRANGE.search(t):
        return True
    if _ACCESSORY.search(t) and not _DEVICE_SPEC.search(t) and (not price or price < 350_000):
        return True
    return False


# 한/영·약칭 동의어 (검색·비교군 매칭 정확도)
# 브랜드가 붙은 형태('lg그램'·'엘지그램')도 모델어(gram)로 통일 → 브랜드 유무·표기와 무관하게 매칭
# (예: 'lg그램' 검색이 '엘지 그램'·'그램 프로'·브랜드 생략 매물까지 다 잡게)
_SYN = {"투프": "tuf", "에이수스": "asus", "젠북": "zenbook", "비보북": "vivobook",
        "lg그램": "gram", "엘지그램": "gram", "엘지": "lg",
        "그램": "gram", "갤럭시북": "galaxybook", "씽크패드": "thinkpad", "리전": "legion",
        "요가": "yoga", "제피러스": "zephyrus", "갤럭시탭": "galaxytab"}
# 주의: '맥북'류는 한/영 혼용이 없고(항상 '맥북'), 복합어(맥북프로) 매핑이 토큰 '프로'와 어긋나므로 매핑 안 함


def _norm_text(s: str) -> str:
    s = (s or "").lower().replace(" ", "")
    for k in sorted(_SYN, key=len, reverse=True):   # 긴 키 먼저(예 'lg그램'을 '그램'보다 먼저 치환)
        s = s.replace(k, _SYN[k])
    return s


_BRANDS = {"asus", "에이수스", "삼성", "samsung", "lg", "엘지", "레노버", "lenovo",
           "hp", "dell", "델", "msi", "acer", "에이서", "apple", "애플", "기가바이트",
           "gigabyte", "마이크로소프트", "microsoft", "노트북", "laptop"}


# 애플실리콘 칩 토큰('m5'·'m1pro'·'m2맥스' 등) — substring 검사에서 빼고 파싱값으로 비교
_CHIP_TOK = re.compile(r"^m[1-5](pro|max|ultra|프로|맥스|울트라)?$")


def title_matches(title: str, query: str) -> bool:
    """제목이 검색어에 부합? 동의어 정규화 후 '브랜드/일반어는 선택, 구분 토큰(라인·모델명)은 필수'.
    (예: 'asus tuf a14' → tuf·a14 필수, asus 선택 → '투프 A14' 매칭, '젠북 A14' 제외)"""
    t = _norm_text(title)
    # 경계 매칭용: 동의어·소문자만 적용하고 '띄어쓰기는 보존'한 제목.
    # (공백을 지우면 'm2 256'→'m2256'처럼 숫자 경계가 사라져, 맨숫자 토큰 경계검사가 깨짐)
    t_spaced = (title or "").lower()
    for _k, _v in _SYN.items():
        t_spaced = t_spaced.replace(_k, _v)
    raw = [w for w in (query or "").lower().replace(",", " ").split() if w]
    # 단위 표기 제거: '16인치'→'16', '13형'→'13' (제목이 '16'만 써도 매칭되게)
    toks = [w for w in (_norm_text(x).replace("인치", "").replace("형", "") for x in raw) if w]
    if not toks:
        return False
    core = [w for w in toks if w not in _BRANDS] or toks   # 구분 토큰(브랜드 제외)
    # 인치 사이즈(13~17)·칩(m5 등)은 raw substring 대신 '파싱된 값'으로 비교
    #  - size: 제목의 '16gb·16 512'(RAM)와 인치 16 혼동 방지
    #  - chip: 'm5'가 'RAM 512'→'ram512' 안의 'm5'에 오매칭되던 문제 방지(검색 m5인데 M2가 잡힘)
    qm = parse_model(query)
    q_size, q_chip, q_ssd, q_year = qm.get("size"), qm.get("chip"), qm.get("ssd"), qm.get("year")
    # 토큰 매칭에서 빼고 '파싱값'으로 비교할 것: 인치(size)·맥칩(chip)·SSD용량·연식(year).
    # (이 숫자들이 제목의 다른 숫자/문자에 substring으로 끼어 오매칭되던 문제 방지)
    # 주의: q_year 는 윈도우 노트북/데스크탑에서만 채워짐 → 맥 검색은 year 영향 0.
    def _excluded(w):
        return bool((q_size and w == q_size) or _CHIP_TOK.match(w)
                    or (q_ssd and w == q_ssd) or (q_year and w == q_year))

    def _tok_in(w: str, idx: int) -> bool:
        # 맨숫자 세대/모델 토큰(갤럭시북'6'·아이폰'16')은 '바로 앞 모델어에 인접'할 때만 인정 →
        # 제목의 256G·NT930·'6개월' 같은 엉뚱한 숫자엔 안 걸림. (스펙숫자는 위에서 이미 제외됨)
        if w.isdigit():
            anchor = toks[idx - 1] if idx > 0 else ""
            if anchor and not anchor.isdigit():
                return re.search(re.escape(anchor) + r"\s*" + re.escape(w) + r"(?!\d)", t_spaced) is not None
            return re.search(r"(?<!\d)" + re.escape(w) + r"(?!\d)", t_spaced) is not None
        return w in t

    core_set = set(core)
    for idx, w in enumerate(toks):
        if w in core_set and not _excluded(w) and not _tok_in(w, idx):
            return False
    if q_size and parse_model(title).get("size") != q_size:   # 쿼리가 16인치면 제목도 16인치여야
        return False
    if q_chip and parse_model(title).get("chip") != q_chip:   # 쿼리가 M5면 제목도 M5여야(M2 제외)
        return False
    if q_ssd and parse_model(title).get("ssd") != q_ssd:      # 쿼리가 SSD 256이면 제목도 256
        return False
    if q_year and parse_model(title).get("year") != q_year:   # 쿼리가 '2025'면 제목/모델코드도 2025 (윈도우만)
        return False
    return True


_SOLD = re.compile(r"판매\s*완료|판매완료|예약\s*중|예약완료|거래\s*완료|sold\s*out|판매됨|품절")


def is_available(it: dict) -> bool:
    """판매중 여부. status 정규화값 + 제목 키워드(안전망) 둘 다 확인."""
    if it.get("status") not in ("available", "", None):
        return False
    return not _SOLD.search(it.get("title", "") or "")   # 제목에 판매완료/예약중이면 제외


# ===== 카테고리 감지 (폰/태블릿 확장) — 맥/노트북은 기존 파서 유지 =====
_TABLET_RE = re.compile(r"아이패드|ipad|갤럭시\s*탭|갤탭|galaxy\s*tab|galaxytab|matepad|미패드|mi\s*pad|레노버\s*탭|탭\s*s\d")
_PHONE_RE = re.compile(
    r"아이폰|iphone|갤럭시\s*s\s*\d|갤럭시\s*z|갤럭시\s*노트|갤럭시\s*a\s*\d|galaxy\s*s\s*\d|galaxy\s*z|galaxy\s*note|"
    r"갤폴드|갤플립|갤럭시\s*폴드|갤럭시\s*플립|폴드\s*[3-9]|플립\s*[3-9]|z\s*fold|z\s*flip|픽셀|pixel|레드미|redmi|샤오미\s*\d")
_MAC_KW = ("맥북", "macbook", "맥미니", "macmini", "mac mini", "아이맥", "imac")
_DESKTOP_RE = re.compile(r"데스크[탑톱]|조립\s*(?:pc|컴퓨터|컴)|조립컴|본체|게이밍\s*(?:pc|컴퓨터|데스크)|타워|올인원|\baio\b")


def detect_category(title: str) -> str:
    """매물 카테고리: mac / laptop / desktop / phone / tablet. (폰·태블릿을 맥북으로 오인 안 하게 최우선)"""
    s = (title or "").lower()
    if _TABLET_RE.search(s):
        return "tablet"
    if _PHONE_RE.search(s):
        return "phone"
    if any(k in s for k in _MAC_KW):
        return "mac"
    if _DESKTOP_RE.search(s):
        return "desktop"
    return "laptop"


# 접두어(rtx/gtx) 없이 숫자만 쓰는 매물이 많아 추론용 — 알려진 GPU 번호
_GPU_NUMS = {"1630", "1650", "1660", "2050", "2060", "2070", "2080",
             "3050", "3060", "3070", "3080", "3090",
             "4050", "4060", "4070", "4080", "4090",
             "5060", "5070", "5080", "5090"}


def _parse_gpu(title: str) -> str | None:
    """그래픽카드 모델 추출 (rtx/gtx/rx + 접두어 없는 '3060/4070' 추론). 띄어쓰기 원문(숫자 인접 병합 방지)."""
    s = (title or "").lower()
    m = re.search(r"(?:geforce)?rtx\s*(\d{3,4})\s*(ti|super)?", s)
    if m:
        return "rtx" + m.group(1) + (m.group(2) or "")
    m = re.search(r"gtx\s*(\d{3,4})\s*(ti|super)?", s)
    if m:
        return "gtx" + m.group(1) + (m.group(2) or "")
    m = re.search(r"(?:radeon)?rx\s*(\d{3,4})\s*(xt)?", s)
    if m:
        return "rx" + m.group(1) + (m.group(2) or "")
    # 접두어 없는 GPU 번호("i5 3060", "리전 5 4060") → 알려진 번호면 추론
    for mm in re.finditer(r"(?<!\d)(\d{4})\s*(ti|super)?(?!\d)", s):
        if mm.group(1) in _GPU_NUMS:
            pre = "gtx" if mm.group(1).startswith("16") else "rtx"
            return pre + mm.group(1) + (mm.group(2) or "")
    return None


def _parse_cpu(title: str) -> str | None:
    """CPU 등급 추출 — 인텔 i시리즈/Core Ultra(루나·메테오레이크), 라이젠, 스냅드래곤 X 등 최신 포함."""
    s = (title or "").lower()
    # 인텔 Core Ultra (Meteor/Lunar/Arrow Lake, 2024~) — 'i7'식 표기 아님
    mu = re.search(r"(?:core\s*)?ultra\s*([3579])|코어\s*울트라\s*([3579])", s)
    if mu:
        return f"Core Ultra {mu.group(1) or mu.group(2)}"
    if re.search(r"루나\s*레이크|메테오\s*레이크|애로우\s*레이크|lunar\s*lake|meteor\s*lake|arrow\s*lake", s):
        return "Core Ultra(신형)"
    # 퀄컴 스냅드래곤 (X Elite/Plus = Windows ARM 노트북, 2024~)
    if re.search(r"snapdragon|스냅드래곤", s):
        xe = re.search(r"x\s*(elite|엘리트|plus|플러스)", s)
        return "스냅드래곤 X " + (xe.group(1).title() if xe else "").strip() if xe else "스냅드래곤"
    mi = re.search(r"i([3579])[- ]?(\d{4,5})(?:[a-z]{0,2})?", s)   # i7-13700 / i7 9400
    if mi:
        num = mi.group(2)
        gen = num[:2] if len(num) >= 5 else num[:1]   # 5자리=13700→13세대, 4자리=9400→9세대
        return f"i{mi.group(1)}-{gen}세대"
    mi2 = re.search(r"(?<![a-z0-9])i([3579])(?![0-9])", s)         # 모델번호 없는 'i7'
    if mi2:
        return f"i{mi2.group(1)}"
    mr = re.search(r"(?:ryzen|라이젠)\s*([3579])\s*(\d{4})?", s)
    if mr:
        return f"ryzen{mr.group(1)}" + (f"-{mr.group(2)[0]}000" if mr.group(2) else "")
    mx = re.search(r"(?<!\d)([3579]\d00)\s*x?3?d?", s)             # 'ryzen' 단어 없는 '5800x3d/5600x'
    if mx and ("x" in s or "3d" in s):
        return f"ryzen(추정 {mx.group(1)})"
    if "인텔" in s or "intel" in s:
        return "intel"
    return None


def _parse_mobile(title: str, cat: str) -> dict:
    """폰/태블릿 속성 파싱 — brand/model/storage (라인/칩 None → 시세는 검색어 기준 비교군 사용)."""
    s = (title or "").lower()
    brand = ("애플" if any(k in s for k in ["아이폰", "iphone", "아이패드", "ipad"])
             else "삼성" if any(k in s for k in ["갤럭시", "galaxy", "갤탭", "갤폴드", "갤플립"])
             else "구글" if ("픽셀" in s or "pixel" in s)
             else "샤오미" if any(k in s for k in ["샤오미", "레드미", "redmi", "미패드", "mi pad"])
             else None)
    # 용량(띄어쓰기 유지한 원문에서 — 모델번호와 안 붙게)
    storage = None
    ms = re.search(r"(?<!\d)(32|64|128|256|512)\s*(?:gb|기가)?(?!\d)", s)
    if ms and re.search(r"(32|64|128|256|512)\s*(?:gb|기가)", s):   # gb 명시된 것 우선(오탐 방지)
        storage = ms.group(1) + "gb"
    elif ms:                                                        # gb 없이 숫자만(폰 흔함)
        storage = ms.group(1) + "gb"
    if re.search(r"1\s*tb|1\s*테라|(?<!\d)1t(?![a-z])", s):
        storage = "1tb"
    # 모델(표시·그룹용, 베스트에포트)
    model = None
    mi = re.search(r"아이폰\s*(\d{1,2})\s*(프로\s*맥스|pro\s*max|프로|pro|플러스|plus|미니|mini|에어|air)?", s)
    mse = re.search(r"아이폰\s*se\s*(\d)?", s)
    mp = re.search(r"아이패드\s*(프로|에어|미니|pro|air|mini)?\s*(\d{1,2})?", s)
    mg = re.search(r"갤럭시\s*(s|z|노트|a)\s*(\d{1,2})\s*(울트라|ultra|플러스|plus|fe)?", s)
    mfold = re.search(r"(?:갤럭시\s*z\s*|갤|z\s*)?(폴드|플립|fold|flip)\s*(\d{1,2})", s)
    mpix = re.search(r"(?:픽셀|pixel)\s*(\d{1,2})\s*(프로|pro|a)?", s)
    if cat == "tablet" and ("갤럭시" in s or "galaxy" in s or "갤탭" in s):
        mt = re.search(r"탭\s*s\s*(\d{1,2})\s*(울트라|ultra|플러스|plus|fe)?", s)
        model = ("갤럭시탭S" + mt.group(1) + (mt.group(2) or "")) if mt else "갤럭시탭"
    elif mp and cat == "tablet":
        var = {"pro": "프로", "air": "에어", "mini": "미니"}.get(mp.group(1), mp.group(1) or "")
        model = "아이패드" + (var or "") + (mp.group(2) or "")
    elif mse:
        model = "아이폰SE" + (mse.group(1) or "")
    elif mi:
        var = {"pro max": "프로맥스", "promax": "프로맥스", "pro": "프로", "plus": "플러스",
               "mini": "미니", "에어": "에어", "air": "에어"}.get((mi.group(2) or "").strip(), (mi.group(2) or ""))
        model = "아이폰" + mi.group(1) + var
    elif mfold:
        kind = {"fold": "폴드", "flip": "플립"}.get(mfold.group(1), mfold.group(1))
        model = "갤럭시Z" + kind + mfold.group(2)
    elif mg:
        ser = {"s": "S", "z": "Z", "노트": "노트", "a": "A"}.get(mg.group(1), mg.group(1).upper())
        var = {"ultra": "울트라", "plus": "플러스"}.get((mg.group(3) or "").strip(), (mg.group(3) or ""))
        model = "갤럭시" + ser + mg.group(2) + var
    elif mpix:
        model = "픽셀" + mpix.group(1) + ({"pro": "프로", "프로": "프로", "a": "a"}.get((mpix.group(2) or "").strip(), ""))
    return {"category": cat, "brand": brand, "model": model, "storage": storage,
            "line": None, "chip": None, "size": None, "ram": None, "ssd": None,
            "gpu_core": None, "fullchip": False, "gpu": None, "cpu": None, "year": None}


def parse_model(title: str) -> dict:
    """제목에서 모델 속성 추출. 폰/태블릿은 모바일 파서로 분기(맥/노트북은 기존 로직)."""
    cat = detect_category(title)
    if cat in ("phone", "tablet"):
        return _parse_mobile(title, cat)
    t = (title or "").lower().replace(" ", "")
    # 라인 — '맥 전용'(에어/프로/미니/네오는 맥북 라인 개념). 윈도우 노트북('갤럭시북 프로'·'그램 프로'
    # 등)의 '프로'를 line=pro 로 잡으면 맥 비교군 경로로 빠져 검색라인(연식·등급) 비교가 안 됨 → cat=='mac'만 설정.
    # (순서 중요: 네오/미니 먼저 — "맥북네오"·"맥미니 m2 pro"가 air/pro로 오분류되지 않게)
    line = None
    if cat == "mac":
        if "네오" in t or "neo" in t:
            line = "neo"
        elif "맥미니" in t or "macmini" in t or "mac미니" in t:
            line = "mini"
        elif "에어" in t or "air" in t:
            line = "air"
        elif "프로" in t or "pro" in t:
            line = "pro"
        elif "맥북" in t or "macbook" in t:
            line = "macbook"

    # 칩 (인텔/네오(A18) 먼저 → M칩과 절대 같은 그룹 안 됨)
    chip = None
    if "인텔" in t or "intel" in t or re.search(r"i[3579](?!\d)", t):
        chip = "intel"
    elif "a18" in t or line == "neo":
        chip = "a18pro"
    else:
        # (?<!gra): 'gram'(LG그램·program)의 m이 뒤 숫자와 'm1'으로 오인되던 버그 방지
        #  예: 'LG Gram 16' → 'gram16' → 'm1'(가짜 애플칩) → 16인치승격 m1_pro → 8GB와 만나 오판단보류
        m = re.search(r"(?<!gra)m([1-5])(pro|max|프로|맥스|울트라|ultra)?", t)   # 한글 프로/맥스/울트라도 인식
        if m:
            var = {"프로": "pro", "맥스": "max", "울트라": "ultra"}.get(m.group(2), m.group(2))
            chip = "m" + m.group(1) + (("_" + var) if var else "")

    size = None
    if cat != "desktop":   # 데스크탑은 화면크기 개념 없음
        # 띄어쓰기 원문에서: 숫자 양옆이 숫자가 아니고(CPU세대 13700의 13 방지), 뒤가 g/기(RAM 16기가) 아닐 때
        # 인치 규칙: '16' 뒤에 (공백/슬래시 후) 숫자(용량)나 g/기(gb·기가)가 오면 인치 아님(RAM/용량).
        # 예: '16 512' '16/512' '16gb' → RAM ;  '16 m5' '16인치' '맥북프로 16' → 인치
        # 단, 뒤따르는 게 '연도(20xx)'면 RAM이 아니라 인치로 인정 ('그램 16 2024'의 16은 인치).
        ms = re.search(r"(?<!\d)(13|14|15|16|17)(?!\d)(?:(?![\s/]*\d)|(?=[\s/]*20\d\d(?!\d)))(?!\s*(?:g|기))(?:\s*(?:인치|형|\"|in))?", (title or "").lower())
        if ms:
            size = ms.group(1)

    ram = None
    # 8~128GB. 띄어쓰기 유지 원문(s)에서 — GPU 숫자(rtx4060)에 RAM이 붙어 안 잡히던 문제 방지.
    # 명시적 RAM 라벨('ram/램/메모리 32gb')을 최우선 → '그래픽 8gb'(GPU VRAM)를 RAM으로 오인 방지.
    # (예: '그래픽 8gb / ram 32gb' → RAM은 32gb. 'vram'은 라벨 매칭에서 제외)
    s_sp = (title or "").lower()
    _RN = r"(8|12|16|18|24|32|36|48|64|96|128)"
    mr = (re.search(r"(?<![a-z])(?:ram|램|메모리)\s*:?\s*" + _RN + r"\s*(?:gb|기가|g)?", s_sp)
          or re.search(_RN + r"\s*(?:gb|기가)\s*(?:ram|램|메모리)", s_sp))   # '32gb 램'
    if mr:
        ram = mr.group(1) + "gb"
    else:
        # 폴백: 맨 'Ngb'. 단, 그래픽 VRAM('그래픽/vram 8gb')은 RAM 아님 → 건너뜀.
        for _m in re.finditer(r"(?<!\d)" + _RN + r"\s*(?:gb|기가|g(?![a-z]))", s_sp):  # 512GB의 12 오인 방지
            if re.search(r"그래픽|vram", s_sp[max(0, _m.start() - 8):_m.start()]):
                continue
            ram = _m.group(1) + "gb"
            break

    ssd = None
    msd = re.search(r"(256|512|1tb|2tb|4tb|1t|2t)", t)
    if msd:
        ssd = msd.group(1).replace("1t", "1tb").replace("2t", "2tb")
        if ssd in ("1tbb", "2tbb"):  # 1tb 가 1t->1tb 중복치환 방지
            ssd = ssd[:-1]

    gpu_core = None
    mg = re.search(r"(\d{1,2})\s*코어?\s*gpu|gpu\s*(\d{1,2})", t)
    if mg:
        gpu_core = (mg.group(1) or mg.group(2))
    fullchip = bool(re.search(r"풀칩|빵칩|max풀|40코어", t))

    # 16인치 보정: 16" 맥북프로는 베이직 M칩 구성이 없음(항상 Pro/Max) →
    # 제목에 'M4'만 적혀 베이직으로 잡힌 16" 매물은 Pro로 승격(베이직 16"는 존재 X → 오탐 0)
    if size == "16" and chip and re.fullmatch(r"m[1-5]", chip):
        chip = chip + "_pro"

    # 연식(출시 세대) — 윈도우 노트북/데스크탑만 (맥은 칩=세대라 None 유지 → Mac 영향 0).
    #  1) LG그램 모델코드 끝자리(=세대): 16Z90P→2021 ... T→2025 (가장 정확)
    #  2) 제목의 '20XX년형/출시/모델' → 출시연도. 그래도 없으면 맨 '20XX'(베스트에포트)
    year = None
    if cat in ("laptop", "desktop"):
        mc = re.search(r"\d{2}z\d{2}([pqrst])(?![a-z0-9])", t)
        if mc:
            year = {"p": "2021", "q": "2022", "r": "2023", "s": "2024", "t": "2025"}[mc.group(1)]
        if not year:
            yt = (title or "").lower()
            my = (re.search(r"(20(?:1[5-9]|2[0-9]))\s*년?\s*(?:형|식|출시|모델|에디션)", yt)
                  or re.search(r"(?<!\d)(20(?:1[5-9]|2[0-9]))(?!\d)", yt))
            if my:
                year = my.group(1)

    return {"category": cat, "brand": None, "model": None, "storage": None,
            "line": line, "chip": chip, "size": size, "ram": ram,
            "ssd": ssd, "gpu_core": gpu_core, "fullchip": fullchip,
            "gpu": _parse_gpu(title), "cpu": _parse_cpu(title), "year": year}


def model_key(parsed: dict) -> str:
    """동일 모델 그룹핑 키 (시세 분포 계산용). 폰/태블릿=카테고리+모델+용량, 그 외=line+chip+size."""
    if parsed.get("category") in ("phone", "tablet"):
        return "/".join([str(parsed.get(x) or "?") for x in ("category", "model", "storage")])
    return "/".join([str(parsed.get(x) or "?") for x in ("line", "chip", "size")])


def clean_listings(listings: list[dict],
                   price_min: int = 100_000, price_max: int = 8_000_000) -> list[dict]:
    """구매글 제거 + 가격 이상치 제거 + URL 중복제거 + 모델 속성 부착."""
    out, seen_id = [], set()
    for it in listings:
        if is_buying_post(it.get("title", "")):
            continue
        price = it.get("price", 0)
        if is_accessory(it.get("title", ""), price):   # 도킹/케이스/충전기 등 액세서리 제외(본체만)
            continue
        if not (price_min <= price <= price_max):
            continue
        # URL 기준 중복제거(제목만 바뀐 '가격내림' 등 같은 매물 1건만; url 없으면 제목+가격)
        iid = it.get("url") or f"{it.get('platform')}|{it.get('title')}|{price}"
        if iid in seen_id:
            continue
        seen_id.add(iid)
        it2 = dict(it)
        it2["model"] = parse_model(it.get("title", ""))
        it2["model_key"] = model_key(it2["model"])
        out.append(it2)
    return out


if __name__ == "__main__":
    import json, pathlib
    from collections import Counter
    cache = pathlib.Path(__file__).resolve().parent.parent.parent / "data" / "listings_cache.json"
    raw = json.loads(cache.read_text(encoding="utf-8"))
    clean = clean_listings(raw)
    print(f"원본 {len(raw)}건 → 정제 {len(clean)}건 (구매글/이상치 {len(raw)-len(clean)}건 제거)")

    keys = Counter(it["model_key"] for it in clean)
    print("\n=== 상위 모델 그룹 (line/chip/size : 건수) ===")
    for k, c in keys.most_common(10):
        prices = sorted(it["price"] for it in clean if it["model_key"] == k)
        med = prices[len(prices)//2]
        print(f"  {k:20} {c:4}건  중앙값 {med:>10,}원")
