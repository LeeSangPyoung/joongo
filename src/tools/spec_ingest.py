"""
온디맨드 스펙 인제스천 — 맥 이외 노트북 라인의 '스펙 티어' 지식을 필요할 때 확보.
- 맥: 기존 RAG(정밀)가 담당 → 여기선 skip
- 그 외(갤럭시북/그램 등): 캐시에 없으면 gpt-4o로 스펙티어 요약 생성 → 캐시(점진적 정밀화)
- 시드: data/laptop_specs.json 에 인기 라인 미리 채움(웹검증값 우선)
효용: "고급형(빵빵한 스펙) 대비 이 매물이 싼지/비싼지" 판단 근거 제공.
"""
from __future__ import annotations
import json
from src.config import get_llm, DATA_DIR

SPEC_FILE = DATA_DIR / "laptop_specs.json"


def _is_mac(s: str) -> bool:
    s = (s or "").lower()
    return any(k in s for k in ["맥북", "macbook", "맥미니", "mac mini", "imac", "macmini"])


def _is_mobile(s: str) -> bool:
    """폰/태블릿은 노트북 스펙티어 생성 대상 아님 → RAG(폰/태블릿 지식)가 담당."""
    s = (s or "").lower()
    return any(k in s for k in ["아이폰", "iphone", "갤럭시s", "갤럭시z", "갤럭시노트", "갤럭시a",
                                "갤폴드", "갤플립", "갤럭시폴드", "갤럭시플립", "픽셀", "pixel",
                                "아이패드", "ipad", "갤럭시탭", "갤탭", "galaxytab"])


def _load() -> dict:
    return json.loads(SPEC_FILE.read_text(encoding="utf-8")) if SPEC_FILE.exists() else {}


def _save(d: dict):
    SPEC_FILE.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def _generate(line: str) -> str:
    llm = get_llm()
    prompt = f"""'{line}' 노트북 라인의 중고 적정가 판단용 '스펙 티어' 요약을 작성하라.
포함: ① 주요 변형/등급과 위치(보급 vs 고급, 예: 프로/울트라) ② 가격을 크게 좌우하는 요소
(CPU 등급, GPU 내장 vs 외장 RTX 등급, RAM, OLED 등) ③ 고급형 vs 보급형 구분 기준 ④ 대략 신품 가격대.
한국 중고시장 기준 5~8줄로 간결히. 확실치 않은 수치는 '추정' 표기. 모르면 일반 노트북 가격결정 요소로.
"""
    try:
        return llm.invoke(prompt).content.strip() + "\n(※ AI 생성 요약 — 참고용)"
    except Exception as e:
        return ""


def get_spec_note(line: str) -> str:
    """라인의 스펙티어 지식 반환. 맥이면 ''(RAG가 담당). 비맥이면 캐시→없으면 생성."""
    line = (line or "").strip()
    if not line or _is_mac(line) or _is_mobile(line):
        return ""
    cache = _load()
    if line in cache:
        return cache[line]
    note = _generate(line)
    if note:
        cache[line] = note
        _save(cache)
    return note


def seed(lines: list[str]):
    """인기 라인 시드(없는 것만 생성)."""
    for ln in lines:
        if not _is_mac(ln):
            get_spec_note(ln)
            print(f"  시드: {ln}")


if __name__ == "__main__":
    # 갤럭시북6는 웹검증값으로 정확히 시드
    cache = _load()
    cache["갤럭시북6"] = (
        "삼성 갤럭시 북6 (2026.1 출시) 스펙 티어:\n"
        "- 등급: 프로(Pro) < 울트라(Ultra). 프로=보급~중급, 울트라=고급(외장 RTX 탑재).\n"
        "- 가격 좌우: CPU(인텔 Core Ultra 시리즈3, 7/9), GPU(프로=내장 / 울트라=RTX 5060·5070), RAM(16/32), OLED.\n"
        "- 신품 대략: 프로 14/16형 260~351만원, 울트라(RTX5060/5070) 462~583만원.\n"
        "- 고급형 신호: '울트라', 'RTX 5060/5070', 'Core Ultra 9', 32GB, OLED. 이런 매물이 프로 가격대면 저렴, 프로인데 울트라급 가격이면 비쌈.\n"
        "(웹검증: news.samsung.com 등)"
    )
    _save(cache)
    print("갤럭시북6 시드(웹검증) 완료")
    seed(["갤럭시북5", "LG 그램", "그램16", "레노버 요가", "삼성 갤럭시북4"])
    print("✅ 시드 완료:", list(_load().keys()))
