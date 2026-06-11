"""
MCP 클라이언트 — MCP 서버의 검색 도구를 사용.
- mcp_search(): MCP 프로토콜 경유 검색 (동기 래퍼)
- search_listings_mcp: 위를 감싼 LangChain @tool → ReAct 수집 에이전트가 'MCP 도구'로 사용
langchain-mcp-adapters 로 stdio MCP 서버에 연결.
"""
from __future__ import annotations
import sys, pathlib, asyncio, json
ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from langchain_core.tools import tool
from langchain_mcp_adapters.client import MultiServerMCPClient

_SERVER_CFG = {
    "joonggo": {
        "url": "http://127.0.0.1:8765/mcp",
        "transport": "streamable_http",
    }
}


def parse_mcp_result(res):
    """MCP 도구 결과 → 파이썬 리스트. 어댑터는 [{'type':'text','text':'<json>'}] 로 반환."""
    if isinstance(res, str):
        return json.loads(res)
    if isinstance(res, list) and res and isinstance(res[0], dict) and "text" in res[0]:
        return json.loads(res[0]["text"])
    return res


def mcp_search(keywords: str, max_price: int = 0) -> list[dict]:
    """MCP 서버에 연결해 검색 도구를 호출 (동기)."""
    async def _run():
        client = MultiServerMCPClient(_SERVER_CFG)
        tools = await client.get_tools()
        tool_obj = next(t for t in tools if t.name == "search_used_listings")
        res = await tool_obj.ainvoke({"keywords": keywords, "max_price": max_price})
        return parse_mcp_result(res)
    return asyncio.run(_run())


@tool
def search_listings_mcp(keywords: str, max_price: int = 0) -> str:
    """(MCP 서버 경유) 중고 매물 검색. keywords=공백구분, max_price>0이면 상한. JSON 반환."""
    return json.dumps(mcp_search(keywords, max_price)[:40], ensure_ascii=False)


if __name__ == "__main__":
    items = mcp_search("맥북 에어 m2", 1_000_000)
    print(f"MCP 경유 검색 결과: {len(items)}건")
    for it in items[:3]:
        print(f"  [{it['platform']}] {it['price']:,}원 {it['title'][:30]}")
