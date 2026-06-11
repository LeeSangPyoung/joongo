"""
A2A 클라이언트 (자문 호스트) — 매물 감정 에이전트에게 A2A로 자문 요청.
a2a-sdk 0.3.19 공식 클라이언트 패턴 (Agent Card 발견 → 메시지 전송).
"""
from __future__ import annotations
import sys, pathlib, json, asyncio
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent))

import httpx
from a2a.client import A2ACardResolver, ClientConfig, ClientFactory, create_text_message_object
from a2a.types import AgentCard, TransportProtocol

APPRAISAL_URL = "http://localhost:10030"


async def appraise_via_a2a_async(listing: dict, base_url: str = APPRAISAL_URL) -> str:
    timeout = httpx.Timeout(30.0, connect=5.0)   # UI 응답성: 30초로 단축
    async with httpx.AsyncClient(timeout=timeout) as hc:
        card = await A2ACardResolver(httpx_client=hc, base_url=base_url).get_agent_card()
        config = ClientConfig(httpx_client=hc,
                              supported_transports=[TransportProtocol.jsonrpc, TransportProtocol.http_json],
                              use_client_preference=True)
        client = ClientFactory(config).create(card)
        msg = create_text_message_object(content=json.dumps(listing, ensure_ascii=False))
        texts = []
        async for ev in client.send_message(msg):
            if isinstance(ev, tuple) and ev:
                task = ev[0]
                try:
                    for art in (task.artifacts or []):
                        for part in art.parts:
                            if hasattr(part.root, "text"):
                                texts.append(part.root.text)
                except Exception:
                    pass
            elif hasattr(ev, "parts"):
                for part in ev.parts:
                    if hasattr(part.root, "text"):
                        texts.append(part.root.text)
        return "\n".join(texts) if texts else "(감정 응답 없음)"


def a2a_consult(payload: dict, base_url: str) -> str:
    """범용 A2A 자문 — payload(JSON)를 base_url 에이전트에 보내고 응답 텍스트 반환. (실패 시 예외 → 호출측 폴백)"""
    return asyncio.run(appraise_via_a2a_async(payload, base_url))


def appraise_via_a2a(listing: dict, base_url: str = APPRAISAL_URL) -> str:
    try:
        return asyncio.run(appraise_via_a2a_async(listing, base_url))
    except httpx.ConnectError:
        return "A2A 감정 에이전트(:10030)에 연결할 수 없어요. 백엔드가 떠 있는지 확인하세요."
    except httpx.TimeoutException:
        return "A2A 감정이 시간 초과(30초)됐어요. 잠시 후 다시 시도해주세요."
    except Exception as e:
        return f"A2A 감정 실패: {type(e).__name__}"


if __name__ == "__main__":
    import time
    from src.a2a_integration.appraisal_server import start_in_thread
    start_in_thread()
    time.sleep(3)  # 서버 기동 대기
    sample = {"title": "맥북에어 13 M2 2022 8/256 미드나이트", "price": 850000, "platform": "test"}
    print("호스트 → A2A 감정 에이전트에 자문 요청...\n")
    print(appraise_via_a2a(sample))
