# 인수인계 (HANDOFF) — 중고호구탈출 프로젝트

> ⚠️ **제출용 아님. 개발 인수인계용.** 다른 에이전트/개발자가 맥락 없이 이어받을 수 있도록 작성.
> 최종 수정 기준: 2026-06-05. 사용자: 이상평(leesp1022@gmail.com). 제출 예정: 차주.

---

## 0. 한 줄 요약
SK AX AI Bootcamp **최종 과제**(나만의 End-to-End AI Agent 서비스). 주제 = **중고 매물(맥북) 적정가·상태·사기·사진 판단 + 알림 멀티에이전트**. 코어 구현·검증 완료, 남은 건 기획서 데모캡처 + (선택) MCP/A2A.

## 1. 위치 / 실행
- 프로젝트: `/Users/leesp/workspace_boot/final_joonggo_agent/`
- venv: `.venv` (Python 3.12, `/opt/homebrew/bin/python3.12` 로 생성). **시스템 python3.9로는 안 됨.**
- 실행: README.md 참고. 요약:
  - 수집: `.venv/bin/python -m src.tools.collectors`
  - 인덱스: `.venv/bin/python -m src.rag.store`
  - 백엔드: `.venv/bin/uvicorn src.api.main:app --port 8500`
  - 프론트: `.venv/bin/streamlit run src/ui/app.py --server.port 8501`
- 전체 파이프라인 단독 검증: `.venv/bin/python -m src.agents.orchestrator`

## 2. 환경/키 (중요 — 망 제약)
`.env`(.gitignore됨)에 `LLM_PROVIDER`로 토글:
- **로컬 개발 = `openai`** : 사용자 OpenAI 키(`OPENAI_API_KEY`, gpt-4o + text-embedding-3-large). **외부망에서 됨.**
  - ⚠️ 현재 .env의 OpenAI 키는 사용자가 채팅에 노출한 것 → **폐기/재발급 예정**. 안 되면 새 키로 교체.
- **제출/사내망 = `azure`** : 과제 제공 AOAI(dev 엔드포인트 `skcc-atl-dev-openai-01`, `gpt-4o`/`text-embedding-3-large`).
  - **로컬 외부망에선 403(VNet 잠김). 사내망/웹IDE에서만 호출 가능.** (확인됨)
  - prd 엔드포인트(`skax-aitl-prd-aoai`)는 "Public access disabled" — 웹IDE 내부 전용.
- `config.py` 의 `get_llm()`/`get_embeddings()` 가 provider 분기. 모든 에이전트가 이걸 사용.
- **배포명=모델명 함정:** azure_deployment 엔 `gpt-4o`(과제 dev) 또는 `aitl-prd-gpt-4o`(prd). `gpt-4.1` 같은 모델명 직접 넣으면 404 DeploymentNotFound.

## 3. 아키텍처 (LangGraph 멀티에이전트)
`src/agents/orchestrator.py` — `StateGraph`:
```
collect ─(dispatch_analyze: Send 팬아웃)─► analyze_one ×N (병렬) ─► rank ─► notify
```
- **collect_node**: `create_react_agent`(ReAct)+`search_listings`(@tool)로 요청 해석·검색. 실패 시 `search_listings_raw` 직접 폴백. `criteria.platforms`로 후보 플랫폼 필터.
- **dispatch_analyze**: 후보(최대 `MAX_ANALYZE=6`)마다 `Send("analyze_one", {item, do_vision})`. 비전은 이미지 있는 상위 `VISION_LIMIT=3`만.
- **analyze_one**: 매물 1건 → pricing+condition+fraud(+vision). `State.analyzed: Annotated[list, operator.add]` 리듀서로 병렬 취합.
- **rank_node**: 종합점수 + 매칭 + must_buy. **공식:**
  - 시세: 저렴 40 / 적정 25 / 비쌈 5 / 판단보류 10
  - 상태등급: rank(S4/A3/B2/C1/정보부족0) × 10
  - 🔋배터리: `battery_score()` (성능% 또는 사이클 파싱, +12~-12)
  - 🚨위험: 주의 -15 / 위험 -60
  - 📷비전: 손상 심함 -12 / 경미 -3 / 스톡사진 -10
  - must_buy(🔥) = 저렴 + 등급≥A + 안전 + 배터리≥0 + 비전손상 작음
- **notify_node**: 통과 매물 정리. (실제 알림채널은 미구현 — 결과 반환만)
- **Memory**: `MemorySaver` checkpointer. ⚠️ `operator.add`+체크포인터 누적 버그 방지 위해 `run()`이 **매 호출 고유 thread_id**(uuid suffix) 사용. 영속 메모리는 watchlist 파일.

## 4. 데이터 레이어
`src/tools/collectors.py` — 3개 플랫폼 (정규화 스키마: platform/title/price/url/image_url/status/free_shipping/location):
- **번개(bunjang)**: 비공식 API `api.bunjang.co.kr/api/1/find_v2.json`. status 0=판매중. product_image 템플릿 치환(`{cnt}`→1,`{res}`→640).
- **당근(daangn)**: 웹페이지 **JSON-LD(ItemList)** 파싱. availability InStock→available 아니면 soldout. **검색결과에 판매완료 다수 섞임**(예: 546건 중 479 soldout).
- **중고나라(joongna)**: `web.joongna.com/search/{q}` 의 **RSC items 배열** 정규식 파싱(`_JN_ITEM`). state 0=판매중. 공식 API(search.joongna.com)는 Cloudflare 차단.
- 상태 정규화: `available`/`reserved`/`soldout`. `preprocess.is_available()`.
- **핵심 설계:** 예약중/완료는 **추천 후보에선 제외(search_listings_raw available_only=True), 적정가 분포엔 포함(load_clean_listings 전체)**. = 실거래가를 시세에 반영.
- `preprocess.clean_listings`: 매입글("삽니다/매입/교환") 제거 + 가격 이상치 제거 + 모델파싱(`parse_model`: line/chip/size/ram/ssd/gpu_core/fullchip). **parse_model 확장**: 라인=air/pro/mini/neo, 칩=m1~m5(+pro/max/ultra)·intel(i3~i9)·a18pro(네오). Intel/mini/neo/기본칩이 M칩과 다른 model_key로 분리(라인≠칩 함정 + 잘못된 비교 방지). size는 '16gb'의 16 오인 방지.
- **비맥 노트북 온디맨드 지원 (`src/tools/spec_ingest.py`)**: 맥 외 라인(갤럭시북/그램 등) 검색 시 ① **데이터 온디맨드**(orchestrator collect: 캐시에 해당 라인<3건이면 `collect_all([keywords])` 실시간 수집→캐시 병합) ② **스펙 온디맨드**(get_spec_note: 맥=skip[RAG담당], 비맥=캐시→없으면 gpt-4o가 스펙티어 생성→data/laptop_specs.json 캐시. 갤럭시북6은 웹검증 시드). dispatch_analyze가 라인 spec_note 1회 조회→pricing에 전달→"고급형 대비 싼/비싼지" 판정. 첫 검색만 느림(수집+생성), 이후 캐시. **Mac=정밀(RAG) / 비맥=Tier2 기본판정**.
- 캐시: `data/listings_cache.json` (현재 ~811건). 실시간 대신 캐시 기본 사용(데모 안정성).
- **본문(description) 보강** (`src/tools/detail.py`): 제목만으론 상태=정보부족 → 본문으로 평가. 당근=JSON-LD description, 중고나라=상세페이지 fetch(본문+다중이미지), 번개=본문은 잠김(제목만).
- **다중 사진 + 번개 사진 (`src/tools/bunjang_detail.py`)**: 비전을 여러 장으로. 중고나라=상세 이미지배열, **번개=API/웹 잠김(토큰필요) → Playwright(헤드리스 크롬)로 상세페이지 렌더해 실제 사진 전체 추출** (data/bunjang_detail.json 캐시). collect_node가 분석대상(MAX_ANALYZE) 번개 매물만 순차 렌더(첫 검색 ~28초, 캐시 후 빠름). **셋업: `python -m playwright install chromium` 필요.** analyze_one은 비전→상태(condition)로 vision_hint 전달해 사진단서가 등급에 반영. **비전이 사진 속 글자 OCR**(배터리 스크린샷 사이클/성능%, 스펙라벨) → battery_in_photo, 텍스트 배터리 없으면 이 값을 cond.battery로 채워 battery_score 반영. 비전 max_images=8.

## 5. RAG
`src/rag/store.py` + `knowledge/*.md` 3종(스펙·**스펙별 가격보정**·감가 / 상태등급 / 사기패턴).
FAISS(`data/vectorstore`), text-embedding-3-large, 1회 빌드. `search(query, k)`로 사용.
시세분석이 "스펙별 가격보정"을 RAG로 인용해 RAM/SSD/GPU코어 차이를 반영(중요 — 기본형 중앙값과 비교하면 고스펙이 억울하게 '비쌈' 됨).

## 6. 과제 요구사항 충족 현황 (전부 충족)
필수: PE✅ / LangGraph 멀티에이전트(단일 아님)✅ / Tool·ReAct·**Memory(단기 MemorySaver + 장기 파일)**✅ / RAG(FAISS)✅ / Streamlit+FastAPI✅ / env·모듈화✅.
선택(전부 적용): Structured Output✅ / 멀티모달 비전✅ / **MCP✅ / A2A✅** / Langfuse 관측✅.
- **MCP** (`src/mcp_integration/`): FastMCP **streamable-http 서버(포트 8765, /mcp)** 가 검색도구 노출(server.py, FastAPI 기동 시 thread 자동 실행), client.py(langchain-mcp-adapters, http transport)로 로드. orchestrator collect가 `USE_MCP=1`(기본) 시 MCP 경유, 실패 시 로컬 폴백. 검색 ~17초.
- **A2A** (`src/a2a_integration/`): '매물 감정 에이전트'를 **a2a-sdk==0.3.19** 커스텀 AgentExecutor로 A2A 서버(포트 10030)에 노출(appraisal_server.py, FastAPI 기동 시 thread로 자동 실행). client.py가 Agent Card 발견→메시지 전송으로 자문. API `/api/appraise`, UI "🤝 A2A 정밀감정". (google-adk 미사용 — 경량)
- **Langfuse** (`config.get_callbacks()`): orchestrator.run의 config.callbacks로 연결. `LANGFUSE_*` 키 있으면 활성, 없으면 [].
- **Memory 심화** (`src/memory/user_memory.py`): data/user_memory.json 에 검색이력/선호/seen 저장. `split_new()`로 재스캔 시 새 매물만 알림. API가 search/scan 시 기록.
- **사진 도용/중복 탐지** (`src/agents/image_dup.py`, imagehash): 매물 이미지 pHash → data/image_hashes.json. 같은 해시=도용 의심 → fraud 점수 가점(2건 +12, 3건+ +30) + 신호. **셋업 시 1회 빌드 필요: `python -m src.agents.image_dup`** (collectors 다음). collect_node가 dup_count 부착.
- **거래 전 사기조회** (UI 사이드바): 계좌/전화 입력 → 더치트/구글/경찰청 조회 딥링크 (예방 행동지원, Fraud 영역).
> 레퍼런스(참고용, 별개 프로젝트): A2A `[실급] A2A로 여행 에이전트 만들기/`(google-adk+a2a-sdk 0.3.19), MCP `[실습] 클라이언트 및 서버 직접 구성하기/`.

## 7. 남은 일 (TODO)
1. **기획서 docs/기획서.md "4.실행결과"** — 실제 데모 화면/영상 캡처 첨부, LangGraph 그래프 이미지.
2. 제출 전환: `.env` `LLM_PROVIDER=azure` + 웹IDE/사내망 업로드. ZIP 업로드 시 Console에서 unzip.
3. OpenAI 키 재발급 후 .env 교체.
4. (선택) Langfuse 실제 키 연결해 트레이스 확인, 품목 확장, Docker.
5. (주의) requirements.txt 에 a2a-sdk==0.3.19 핀 — 버전 올리면 API 깨짐(1.x 구조 다름).

## 8. 알려진 이슈 / 주의(gotcha)
- **ReAct 키워드 드리프트**: collect의 ReAct가 가끔 'm2'를 빼고 검색해 M1 등이 섞임. 정밀화 여지.
- **사기탐지 structured output 폭주**: gpt-4o가 LengthFinishReasonError 낸 적 있어 → **점수는 룰 결정론적, 설명만 LLM**(폴백)으로 바꿈. 유지할 것.
- **스펙 그룹 한계**: model_key는 line/chip/size까지만. RAM/SSD는 find_comparables에서 좁히고 부족하면 RAG보정. GPU코어 파싱은 best-effort.
- **속도**: 검색 1회 ~18초(Send 병렬, MAX_ANALYZE=4/VISION_LIMIT=2). 매물내부(시세→상태→사기→비전)는 순차.
- **MCP는 HTTP(streamable-http, 포트 8765)로 동작, USE_MCP=1(앱에서 실제 사용)**: 과거 stdio 방식은 uvicorn 워커에서 asyncio 서브프로세스 watcher 제약으로 180초+ 멈춤이 있었음 → **stdio→HTTP 전환으로 근본 해결**(서브프로세스 안 띄움). FastAPI 기동 시 `mcp_integration.server.start_http_in_thread()`로 MCP 서버 자동 실행. 검색 ~17초.
- **deprecation 경고**: `langchain_community` FAISS, `create_react_agent`(→langchain.agents) — 동작엔 무해.
- **vision**: gpt-4o는 webp/jpg 지원. 첫 사진이 홍보텍스트컷이면 '판단불가' 나올 수 있음.
- **당근 지역**: collect_daangn region 기본 '역삼동-6035'. 지역별 결과 다름. UI엔 미노출(향후).

## 9. 더 큰 맥락(메모리)
사용자 영구 메모리: `/Users/leesp/.claude/projects/-Users-leesp-workspace-boot/memory/` (MEMORY.md 인덱스). 관련 파일:
- `project-final-assignment-used-market.md` (이 과제 요구사항·데이터소스)
- `reference-skax-webide-constraints.md` (웹IDE 제약·AOAI 엔드포인트 3종)
- `reference-a2a-local-project.md`, `reference-mcp-a2a-concepts.md` (MCP/A2A 참고)
