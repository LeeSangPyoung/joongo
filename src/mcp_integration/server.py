"""
MCP 서버 — 중고 매물 검색 도구를 MCP 프로토콜로 노출 (FastMCP).
HTTP(streamable-http, 포트 8765)로 서비스 → uvicorn 워커 안 subprocess 이슈 회피.
FastAPI 기동 시 start_http_in_thread()로 자동 실행.
"""
import sys, pathlib, json, threading
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent))

from mcp.server.fastmcp import FastMCP
from src.tools.search_tool import search_listings_raw

MCP_PORT = 8765
mcp = FastMCP("joonggo-search", host="127.0.0.1", port=MCP_PORT)


@mcp.tool()
def search_used_listings(keywords: str, max_price: int = 0) -> str:
    """중고 매물(맥북)을 검색한다. keywords=공백구분 키워드, max_price>0이면 가격상한.
    판매중 매물만, JSON 리스트(최대 30건)로 반환."""
    return json.dumps(search_listings_raw(keywords, max_price)[:30], ensure_ascii=False)


def start_http_in_thread():
    """MCP 서버를 streamable-http 로 백그라운드 기동 (포트 8765, 엔드포인트 /mcp)."""
    t = threading.Thread(target=lambda: mcp.run(transport="streamable-http"), daemon=True)
    t.start()
    return t


if __name__ == "__main__":
    import time
    start_http_in_thread()
    print(f"MCP HTTP 서버 실행: http://127.0.0.1:{MCP_PORT}/mcp")
    time.sleep(3600)
