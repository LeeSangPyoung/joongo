"""
부품 가치 보정 — GPU/CPU/RAM/SSD 중고 단가 참조표로 '사양별 천지차별' 시세를 보정.
- 데스크탑/조립PC: 부품가 합산이 가격의 핵심(특히 GPU). LLM에 부품 단가 참고 제공.
- 노트북: 부품 단품 거래는 안 되지만 GPU/RAM/SSD 등급 신호로 사양 보정.
- 맥/폰/태블릿: 해당 없음(빈 문자열).
참조표는 data/component_prices.json (주기 갱신). 정밀 견적이 아니라 'LLM 판단 보정용 참고'.
"""
from __future__ import annotations
import json
from src.config import DATA_DIR

PRICE_FILE = DATA_DIR / "component_prices.json"


def _load() -> dict:
    try:
        return json.loads(PRICE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def component_value_note(m: dict) -> str:
    """매물 모델 dict → 부품 가치 참고 문자열(시세 프롬프트 주입용). 노트북/데스크탑만."""
    cat = m.get("category")
    if cat not in ("laptop", "desktop"):
        return ""
    p = _load()
    gpu_tbl = p.get("gpu", {})
    ssd_tbl = p.get("ssd", {})
    cpu_hint = p.get("cpu_hint", {})
    bits = []

    gpu = (m.get("gpu") or "").lower()
    if gpu:
        val = gpu_tbl.get(gpu) or gpu_tbl.get(gpu.replace("super", "")) or gpu_tbl.get(gpu.replace("ti", ""))
        if val:
            bits.append(f"GPU {gpu.upper()} 중고 단품 ≈ {val}만원" + ("(데스크탑 기준)" if cat == "desktop" else "(노트북 내장=등급신호)"))
        else:
            bits.append(f"GPU {gpu.upper()} 탑재")
    else:
        bits.append("외장 GPU 미표기/내장그래픽(게이밍 아님 → 저사양)")

    cpu = (m.get("cpu") or "")
    if cpu:
        base = cpu.split("-")[0]
        tier = cpu_hint.get(base, "")
        bits.append(f"CPU {cpu}" + (f"({tier})" if tier else ""))

    ram = m.get("ram")
    if ram:
        bits.append(f"RAM {ram.upper()}")
    ssd = m.get("ssd")
    if ssd:
        sval = ssd_tbl.get(ssd.replace("gb", ""))
        bits.append(f"SSD {ssd.upper()}" + (f"(≈+{sval}만원)" if sval else ""))

    head = ("[부품 시세 참고 — 데스크탑/조립PC는 부품가(특히 GPU) 합산이 가격 핵심]"
            if cat == "desktop" else
            "[부품 사양 — GPU/RAM/SSD 차이가 같은 모델이라도 시세를 크게 가름]")
    return head + "\n" + " · ".join(bits) + \
        "\n(※ 부품가는 중고 변동 큼 — 고사양일수록 시세 상단이 정상, 저사양이면 싸야 정상)"


if __name__ == "__main__":
    from src.tools.preprocess import parse_model
    for t in ["조립컴퓨터 라이젠7 7800X RTX4080 32GB 1TB", "ASUS TUF i7 RTX4060 16GB 512",
              "삼성 데스크탑 i5 내장그래픽 16GB", "맥북에어 m2 256", "아이폰 15 256"]:
        m = parse_model(t)
        print(f"\n[{t}]\n{component_value_note(m) or '(해당 없음)'}")
