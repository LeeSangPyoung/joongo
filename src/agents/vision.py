"""
비전 상태평가 — 매물 사진(gpt-4o vision)으로 실물 상태 분석.
옵션 모듈: 이미지 없거나 실패하면 None 반환(텍스트 상태평가로 폴백 → 코어 안 깨짐).
gpt-4o 는 OpenAI/Azure 둘 다 vision 지원 → 토글 그대로 동작.
"""
from __future__ import annotations
import os, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent))

from pydantic import BaseModel, Field
from langchain_core.messages import HumanMessage
from src.config import get_llm

# 비전에 넣을 사진 수. 무료등급(30k TPM)은 6 권장, 제출 Azure는 .env에서 12로.
VISION_MAX_IMAGES = int(os.getenv("VISION_MAX_IMAGES", "6"))
# 비전 모델 — 로컬(OpenAI)에서 OCR·손상 판단 정확도 위해 기본 gpt-4o. .env의 VISION_MODEL로 변경 가능(예 gpt-4o-mini).
VISION_MODEL = os.getenv("VISION_MODEL", "gpt-4o")


class VisionResult(BaseModel):
    damage_level: str = Field(description="'없음' | '경미' | '심함' | '판단불가' (외관 손상 정도)")
    visible_points: list[str] = Field(description="사진에서 보이는 상태 단서(기스/찍힘/액정/구성품 등)")
    battery_in_photo: str = Field(description="배터리 성능/사이클 스크린샷이 보이면 그 값, 없으면 '없음'")
    specs_in_photo: str = Field(description="사진(이 Mac에 관하여/시스템정보/스펙 스티커)에서 읽은 칩·메모리·저장. 예: 'M2, 16GB, 512GB'. 없으면 '없음'")
    is_stock_photo: bool = Field(description="실물이 아닌 제품 홍보컷/스톡 이미지로 의심되면 true")
    note: str = Field(description="1문장 종합 코멘트")


def assess_vision(image_urls, max_images: int = VISION_MAX_IMAGES) -> dict | None:
    """매물 사진(여러 장)으로 상태 평가 + 사진 속 글자 OCR. image_urls: str 또는 list."""
    if isinstance(image_urls, str):
        image_urls = [image_urls]
    image_urls = [u for u in (image_urls or []) if u][:max_images]
    if not image_urls:
        return None
    try:
        llm = get_llm(model=VISION_MODEL).with_structured_output(VisionResult)
        content = [{"type": "text", "text":
                    f"이 중고 전자기기(노트북·데스크탑·스마트폰·태블릿) 매물 사진 {len(image_urls)}장을 모두 꼼꼼히 분석하라.\n"
                    "1) 외관 손상(기스/찍힘/눌림/깨짐), 액정 상태(파손/멍/번인/잔상), 구성품 평가.\n"
                    "   ⚠️ 손상은 '명백히 보일 때만' 표기하라. **보호비닐/필름·반사·그림자·조명·촬영각도·"
                    "포장 박스·먼지**는 손상이 아니다. 애매하거나 확신 없으면 '손상 없음' 또는 '확인 불가'로 하고 "
                    "**없는 흠집을 지어내지 마라.** 미개봉·풀박스·보호필름 상태면 외관은 '깨끗'으로 본다.\n"
                    "2) 사진 속 '글자·숫자'를 정확히 읽어라(OCR): ① 배터리 정보 — 노트북: 사이클 수·성능 최대치(%) / "
                    "폰·태블릿: 설정>일반>정보 또는 배터리 성능 '최대 성능 ##%'·사이클 ② **시스템/기기 정보 스크린샷** — "
                    "Mac '이 Mac에 관하여' / Windows 시스템정보·장치관리자 / **아이폰·갤럭시 '설정>일반>정보'(모델명·용량·iOS)** 의 "
                    "**프로세서(M2·라이젠9·i7·A17 등)·메모리(RAM)·그래픽(GPU)·저장/용량** ③ 스펙 스티커·IMEI 가림 여부.\n"
                    "3) battery_in_photo='사이클 306, 성능 86%' 또는 '최대 성능 89%' 형태, "
                    "specs_in_photo='아이폰15프로, 256GB' / 'Ryzen 9, 16GB, RTX 3050Ti, 512GB' 처럼 읽은 값 모두 기록(없으면 '없음').\n"
                    "4) 실물이 아닌 홍보용 제품컷(스톡)으로 의심되는지 판단."}]
        for u in image_urls:
            content.append({"type": "image_url", "image_url": {"url": u}})
        # max_tokens 상한: 구조화 출력이 폭주(16384)해 LengthFinishReasonError 나는 것 방지
        r = llm.invoke([HumanMessage(content=content)], max_tokens=1500)
        return {"damage_level": r.damage_level, "visible_points": r.visible_points,
                "battery_in_photo": r.battery_in_photo, "specs_in_photo": r.specs_in_photo,
                "is_stock_photo": r.is_stock_photo, "note": r.note}
    except Exception as e:
        # 사진 분석 실패해도 다른 판정(시세·상태·사기)은 계속 → 조용히 생략(UI에 'error' 노출 X)
        print(f"[vision] 분석 생략: {type(e).__name__}: {e}")
        return None


if __name__ == "__main__":
    import json
    cache = pathlib.Path(__file__).resolve().parent.parent.parent / "data" / "listings_cache.json"
    data = json.loads(cache.read_text(encoding="utf-8"))
    # 이미지 있는 판매 맥북 에어 매물 2건
    from src.tools.preprocess import is_buying_post
    picks = [x for x in data if x.get("image_url") and not is_buying_post(x["title"])
             and "에어" in x["title"]][:2]
    for s in picks:
        print(f"\n매물: {s['title'][:40]} | {s['price']:,}원")
        print(f"  img: {s['image_url']}")
        v = assess_vision(s["image_url"])
        print(f"  비전: {v}")
