"""
A2A 서버 — '매물 감정(Appraisal) 에이전트'를 A2A 프로토콜로 노출.
다른 에이전트(호스트/자문)가 A2A로 매물을 보내면 시세·상태·사기를 종합 감정해 응답.
a2a-sdk 0.3.19, 커스텀 AgentExecutor (google-adk 의존 없음).
"""
from __future__ import annotations
import sys, pathlib, json, asyncio, threading
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent))

import uvicorn
from a2a.server.apps import A2AStarletteApplication
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import InMemoryTaskStore
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.types import AgentCard, AgentCapabilities, AgentSkill, TransportProtocol
from a2a.utils import new_agent_text_message

from src.agents.pricing import assess_price
from src.agents.condition import assess_condition
from src.agents.fraud import assess_fraud
from src.tools.search_tool import load_clean_listings
from src.tools.preprocess import parse_model, model_key, detect_category

# 카테고리별 직거래 체크리스트 힌트 (폰에 '배터리 사이클' 같은 노트북 항목이 안 나오게)
_CHECK_HINTS = {
    "phone": "배터리 '최대 성능(%)' · 아이클라우드/삼성·구글 '계정 잠금' 해제 확인 · "
             "IMEI로 분실/블랙리스트 조회 · 액정 깨짐·번인 · 자급제/할부 완납 여부",
    "tablet": "계정(아이클라우드/삼성) 잠금 해제 · 액정 파손·번인 · 애플펜슬/키보드 등 구성품 · 셀룰러 분실 여부",
    "desktop": "현장 부팅·GPU 인식·발열/온도 확인 · 채굴(마이닝) 카드 여부 · 부품이 사진/표기와 일치 · 파워 노후",
    "laptop": "배터리 성능/사이클 · 액정 상태 · 발열 · 외장 GPU(RTX) 사양 일치 · 정품/시리얼",
    "mac": "배터리 사이클/성능 · 액정 · 시리얼로 보증 조회 · 풀박스/구성품",
}
from src.config import get_llm

PORT = 10030
PRICE_PORT = 10031   # 시세·흥정 전문 에이전트
FRAUD_PORT = 10032   # 사기·안전 전문 에이전트


class SpecialistExecutor(AgentExecutor):
    """역할 특화 A2A 전문 에이전트(시세전문/사기전문). 매물 컨텍스트를 받아 자기 분야만 자문."""

    def __init__(self, role_name: str, instruction: str):
        self.role_name = role_name
        self.instruction = instruction

    def _advise(self, payload: dict) -> str:
        ctx = payload.get("ctx", "")
        cat = payload.get("cat_label", "전자기기")
        hint = payload.get("check_hint", "")
        prompt = (f"{self.instruction}\n\n[매물 분석 정보]\n{ctx}\n"
                  f"기기 종류: {cat} / 점검 포인트: {hint}\n\n간결하게 3~4줄로만 답하라.")
        try:
            return get_llm().invoke(prompt).content.strip()
        except Exception as e:
            return f"({self.role_name} 자문 오류: {type(e).__name__})"

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        try:
            payload = json.loads(context.get_user_input() or "{}")
        except Exception:
            payload = {"ctx": context.get_user_input() or ""}
        out = await asyncio.to_thread(self._advise, payload)
        await event_queue.enqueue_event(new_agent_text_message(out))

    async def cancel(self, context, event_queue):
        raise Exception("cancel not supported")


_PRICE_INSTRUCTION = ("너는 중고 '시세·흥정' 전문가다. 가격 적정성 판단과 **흥정 목표가(구체 금액)**, "
                      "가격 협상 팁만 다룬다. 상태/사기 얘기는 하지 마라.")
_FRAUD_INSTRUCTION = ("너는 중고 '사기·안전거래' 전문가다. 사기 위험 신호와 **직거래 안전 체크리스트**(기기 맞춤), "
                      "판매자에게 물어볼 질문만 다룬다. 가격 적정성은 언급하지 마라.")


def _final_decision(verdict: str, risk: str, grade: str) -> str:
    """종합 결론(결정론적) — 소심하게 '뜸들인다'만 나오지 않게 명확한 규칙으로 산다/뜸들인다/패스 결정."""
    if verdict in ("저렴", "적정") and risk != "위험" and grade in ("S", "A"):
        tail = "  (시세보다 싼 편이라 실물·사유만 한 번 더 확인)" if risk == "주의" else ""
        return ("🏁 최종: 산다 — 시세 적정·상태 좋음·치명적 위험 없음. "
                "좋은 매물이에요, 체크리스트만 확인하고 사세요." + tail)
    if verdict in ("비쌈", "판단보류") or risk == "위험" or grade == "C":
        why = []
        if verdict == "비쌈": why.append("시세보다 비쌈")
        if verdict == "판단보류": why.append("의심스럽게 쌈")
        if risk == "위험": why.append("사기 위험 높음")
        if grade == "C": why.append("상태 미흡")
        return f"🏁 최종: 패스 — {' · '.join(why)}. 무리하지 마세요."
    return (f"🏁 최종: 뜸들인다 — 나쁘진 않지만 애매한 구석이 있어요(상태 {grade}). "
            "체크리스트 확인 후 결정하세요.")


class AppraisalExecutor(AgentExecutor):
    """매물 JSON 을 받아 종합 감정 텍스트를 반환하는 A2A 에이전트."""

    def _appraise(self, listing: dict) -> str:
        a = listing.get("analysis") or {}
        if a:   # 카드에서 이미 분석한 결과 사용 (사진 OCR 배터리 등 일관성 + 토큰 절약)
            verdict, fair = a.get("verdict", "-"), a.get("fair_price_range", "-")
            grade = a.get("grade", "-")
            battery = a.get("battery_note") or a.get("battery", "-")
            risk, score = a.get("risk", "-"), a.get("fraud_score", 0)
            vnote = a.get("vision_note", "")
            cur_m, past_m = a.get("current_median"), a.get("past_median")
        else:   # 단독 호출 폴백: 제목 기반 직접 분석
            alll = load_clean_listings()
            if "model_key" not in listing:
                listing["model"] = parse_model(listing.get("title", ""))
                listing["model_key"] = model_key(listing["model"])
            p, c, f = assess_price(listing, alll), assess_condition(listing), assess_fraud(listing, alll)
            verdict, fair, grade = p["verdict"], p["fair_price_range"], c["grade"]
            battery, risk, score, vnote = c.get("battery", "-"), f["risk"], f["score"], ""
            cur_m = (p.get("current_stats") or {}).get("median")
            past_m = (p.get("past_stats") or {}).get("median")
        # 기기 종류 감지 → 카테고리별 맞춤 체크리스트 (폰에 노트북 항목 안 나오게)
        cat = detect_category(listing.get("title", ""))
        cat_label = {"phone": "스마트폰", "tablet": "태블릿", "desktop": "데스크탑/조립PC",
                     "laptop": "노트북", "mac": "맥(노트북)"}.get(cat, "전자기기")
        check_hint = _CHECK_HINTS.get(cat, _CHECK_HINTS["laptop"])
        # 카드(빠른 판정)와 차별화 — '이거 살까 말까' 실전 심화 구매조언
        ctx = (f"기기 종류: {cat_label}\n"
               f"매물: {listing.get('title','')} / {listing.get('price',0):,}원\n"
               f"시세: {verdict} (적정가 {fair}); 현재중앙값 {cur_m}, 과거중앙값 {past_m}\n"
               f"상태: {grade}, 배터리 {battery}\n사진분석: {vnote or '없음'}\n"
               f"사기위험: {risk}({score})")
        head = (f"🤝 [A2A 협업 감정] {listing.get('title','')[:40]} / {listing.get('price',0):,}원\n"
                f"요약: 시세 {verdict} · 상태 {grade} · {battery} · 위험 {risk}")
        # ── A2A 협업: 시세전문·사기전문 에이전트에게 자문 → 호스트가 종합 ──
        try:
            from src.a2a_integration.client import a2a_consult
            payload = {"ctx": ctx, "cat_label": cat_label, "check_hint": check_hint}
            price_advice = a2a_consult(payload, f"http://localhost:{PRICE_PORT}")
            fraud_advice = a2a_consult(payload, f"http://localhost:{FRAUD_PORT}")
            synth = _final_decision(verdict, risk, grade)   # 종합 결론은 결정론적(일관·명확)
            return (f"{head}\n\n📊 [시세·흥정 전문 에이전트]\n{price_advice}\n\n"
                    f"🛡 [사기·안전 전문 에이전트]\n{fraud_advice}\n\n{synth}")
        except Exception as e:
            print(f"[A2A 협업] 전문 에이전트 자문 실패→단일감정 폴백: {type(e).__name__}: {e}")
        # ── 폴백: 단일 에이전트 종합 감정 ──
        prompt = (
            f"너는 중고 거래 베테랑 구매 자문가다. 이 매물은 '{cat_label}'이다. 아래 분석을 바탕으로 "
            "'이거 살까 말까' 실전 구매 조언을 한국어로, 군더더기 없이 작성하라.\n\n" + ctx + "\n\n"
            f"중요: 체크리스트/질문은 반드시 '{cat_label}'에 맞게. 점검 포인트: {check_hint}\n\n"
            "형식:\n🎯 흥정 목표가: (구체 금액)\n"
            f"✅ 직거래 체크리스트: ({cat_label} 맞춤 3~4개)\n"
            "❓ 판매자 질문: (2~3개)\n🏁 최종 추천: '산다/뜸들인다/패스' + 한 줄 이유")
        try:
            advice = get_llm().invoke(prompt).content.strip()
        except Exception as e:
            advice = f"(구매조언 생성 일시오류: {type(e).__name__})"
        return f"{head}\n\n{advice}"

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        text = context.get_user_input() or ""
        try:
            listing = json.loads(text)
        except Exception:
            listing = {"title": text, "price": 0}
        summary = await asyncio.to_thread(self._appraise, listing)
        await event_queue.enqueue_event(new_agent_text_message(summary))

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        raise Exception("cancel not supported")


def build_app():
    card = AgentCard(
        name="매물 감정 에이전트",
        url=f"http://localhost:{PORT}",
        description="중고 매물의 적정가/상태/사기위험을 종합 감정합니다 (A2A).",
        version="1.0",
        capabilities=AgentCapabilities(streaming=True),
        default_input_modes=["text/plain", "application/json"],
        default_output_modes=["text/plain"],
        preferred_transport=TransportProtocol.jsonrpc,
        skills=[AgentSkill(
            id="appraise_listing", name="매물 감정",
            description="매물(제목/가격)을 받아 시세·상태·사기위험을 종합 판정",
            tags=["감정", "시세", "사기", "상태"],
            examples=['{"title":"맥북에어 m2 256", "price":850000}'],
        )],
    )
    handler = DefaultRequestHandler(agent_executor=AppraisalExecutor(), task_store=InMemoryTaskStore())
    return A2AStarletteApplication(agent_card=card, http_handler=handler)


def _build_specialist(port: int, name: str, desc: str, executor: SpecialistExecutor):
    card = AgentCard(
        name=name, url=f"http://localhost:{port}", description=desc, version="1.0",
        capabilities=AgentCapabilities(streaming=True),
        default_input_modes=["text/plain", "application/json"], default_output_modes=["text/plain"],
        preferred_transport=TransportProtocol.jsonrpc,
        skills=[AgentSkill(id="advise", name=name, description=desc, tags=["자문"], examples=["{}"])],
    )
    handler = DefaultRequestHandler(agent_executor=executor, task_store=InMemoryTaskStore())
    return A2AStarletteApplication(agent_card=card, http_handler=handler)


def _serve(app, port):
    threading.Thread(target=lambda: uvicorn.run(app.build(), host="127.0.0.1", port=port, log_level="error"),
                     daemon=True).start()


def start_in_thread(port: int = PORT) -> threading.Thread:
    """A2A 감정 호스트 + 시세전문·사기전문 전문 에이전트 3개를 백그라운드로 기동(협업 구조)."""
    _serve(_build_specialist(PRICE_PORT, "시세·흥정 전문 에이전트",
                             "중고 시세 적정성·흥정 목표가 자문 (A2A)",
                             SpecialistExecutor("시세전문", _PRICE_INSTRUCTION)), PRICE_PORT)
    _serve(_build_specialist(FRAUD_PORT, "사기·안전 전문 에이전트",
                             "중고 사기위험·직거래 안전 체크 자문 (A2A)",
                             SpecialistExecutor("사기전문", _FRAUD_INSTRUCTION)), FRAUD_PORT)
    t = threading.Thread(
        target=lambda: uvicorn.run(build_app().build(), host="127.0.0.1", port=port, log_level="error"),
        daemon=True)
    t.start()
    return t


if __name__ == "__main__":
    import time
    start_in_thread()
    print(f"A2A 감정 서버 실행 중: http://localhost:{PORT}")
    time.sleep(3600)
