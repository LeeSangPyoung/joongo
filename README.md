# 중고호구탈출

중고 전자기기(맥 · 윈도우 노트북 · 데스크탑/조립PC · 스마트폰 · 태블릿)를 여러 플랫폼에서
한 번에 모아 **시세 · 상태 · 배터리 · 사기위험**을 AI가 판정해, "호구 잡히지 않게"
도와주는 **멀티에이전트 서비스**입니다.

- 자연어로 검색하면 당근·중고나라·번개 매물을 모아 **종합 판정 카드**로 보여줍니다.
- 관심조건을 등록하면 **5분마다 자동 스캔**해, 진짜 살 만한 매물만 골라 알림합니다.

---

## 핵심 기능

- **실시간 분석** — 자연어 입력(예: "상태좋은 맥북에어 13 m4 120만원 이하")
  → 3개 플랫폼 수집 → 시세 · 상태(등급/배터리) · 사기위험 · 사진(비전) 판정 → 종합점수 정렬
  - 매입글(구매합니다) · 예약중/판매완료 · 부품용(고장) · 중복 매물 **자동 제외**
  - 동일 모델 시세 분포 + **부품(GPU/CPU/RAM/SSD) 가치 보정**으로 사양별 가격차 정밀 반영

- **관심목록 자동 모니터링** — 조건 등록 → 5분 자동스캔(on/off 토글로 토큰 관리)
  → 변동분만 알림: 🔔 새 매물 / 💸 가격 인하 / 🔥 역대 최저가 / 🚫 구매불가(삭제·판매완료)
  - 찾은 좋은 매물은 **누적 기억**되어 재스캔해도 사라지지 않음

- **A2A 협업 정밀감정** — 감정 호스트가 '시세·흥정 전문' '사기·안전 전문' 두 에이전트에게
  자문 후 종합 → 흥정 목표가 + 직거래 체크리스트 + 최종 결론(산다 / 뜸들인다 / 패스)

- **거래 전 사기조회** — 계좌/전화 입력 → 더치트·경찰청 조회 딥링크
- **사진 도용 탐지(pHash)**, **멀티모달 비전(gpt-4o)** — 사진으로 외관·구성품·배터리 OCR

---

## 기술 구조

- **프론트엔드** : Streamlit (실시간 분석 / 관심목록 / 알림 탭)
- **백엔드** : FastAPI (검색 · 관심목록 · 스캔 · 알림 · A2A · 자동스캔 엔드포인트)
- **엔진** : LangGraph StateGraph — `collect → (Send 병렬) analyze → rank → notify`
  - 매물별 분석을 Send 팬아웃(map-reduce)으로 동시 처리 (검색 1회 약 22초)
- **분석 에이전트 5종**(시세 · 상태 · 사기 · 비전 · 의도추출) — 모두 **Pydantic 구조화 출력**
- **RAG** : FAISS + text-embedding-3-large, 지식문서 19종(시세·감가·상태기준·사기패턴·부품시세 등)
- **MCP** : 검색 도구를 MCP 서버(:8765)로 노출, 수집 에이전트가 MCP 경유 호출
- **A2A** : 감정 협업 — 호스트(:10030) + 시세전문(:10031) + 사기전문(:10032)
- **장기 메모리** : 검색이력·내 동네·본 매물을 파일로 영속(재스캔 시 신규만 알림)
- **LLM** : gpt-4o(+vision). `.env`의 `LLM_PROVIDER` 한 줄로 OpenAI ↔ Azure AOAI 전환(임베딩 동일 모델)

---

## 실행 방법

### A. 사이트 내 웹 IDE (사내망 · Azure AOAI)

```bash
# 1) 업로드한 zip을 콘솔에서 압축 해제
unzip final_joonggo_src.zip
cd final_joonggo_agent

# 2) 가상환경(venv) 생성 + 활성화
python -m venv .venv
source .venv/bin/activate          # 프롬프트 앞에 (.venv) 표시되면 성공

# 3) 패키지 설치 (venv 안 → 권한문제 없음)
pip install -r requirements.txt
playwright install chromium   # (번개 상세사진 렌더용) 생략 시 번개는 대표 1장만 — 당근·중고나라는 불필요

# 4) .env 작성 (웹 IDE는 콘솔의 PRD 엔드포인트 사용)
#    LLM_PROVIDER=azure
#    AOAI_ENDPOINT=<콘솔의 prd 엔드포인트>
#    AOAI_API_KEY=<콘솔의 prd 키>
#    AOAI_DEPLOY_GPT4O=aitl-prd-gpt-4o
#    AOAI_DEPLOY_EMBED_3_LARGE=aitl-prd-text-embedding-3-large
#    AOAI_API_VERSION=2024-05-01-preview

# 5) RAG 인덱스 빌드 (Azure 임베딩)
python -m src.setup

# 6) 실행 (venv 활성화 상태면 -m 불필요)
uvicorn src.api.main:app --port 8500          # MCP·A2A 서버 자동 기동
# Streamlit — 웹 IDE는 프록시 경로에 맞춰 baseUrlPath 지정 필수 (07740 자리 = 본인 사용자 ID)
streamlit run src/ui/app.py --server.port 8501 --server.address 0.0.0.0 \
  --server.baseUrlPath sandbox-streamlit/07740 \
  --server.enableCORS false --server.enableXsrfProtection false
# → "STREAMLIT 실행" 버튼 또는 sandbox URL(skax.ai-talentlab.com/sandbox-streamlit/본인ID/)로 접속
```

> ※ 새 콘솔 탭을 열면 `source .venv/bin/activate` 를 다시 실행하세요.
> (activate 없이 쓰려면 `.venv/bin/uvicorn ...`, `.venv/bin/streamlit ...` 처럼 전체 경로 사용)

### B. 로컬 개발 (OpenAI)

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
# .env : LLM_PROVIDER=openai, OPENAI_API_KEY=...
.venv/bin/python -m src.setup
.venv/bin/uvicorn src.api.main:app --port 8500
.venv/bin/streamlit run src/ui/app.py --server.port 8501
```

> 사내망/제출 환경에서는 외부 중고 플랫폼 실시간 수집이 제한될 수 있습니다.
> 이 경우에도 동봉된 `data/listings_cache.json` 캐시로 **검색·판정·RAG·A2A가 정상 동작**합니다.

---

## 평가 항목 — 구현 위치

| 항목 | 위치 |
|---|---|
| Prompt Engineering (역할·CoT·Few-shot) | `src/agents/*.py` |
| LangGraph 멀티에이전트 (Send 병렬) | `src/agents/orchestrator.py` |
| RAG (FAISS) | `src/rag/store.py` + `knowledge/` |
| Structured Output (Pydantic 5종) | `src/agents/{pricing,condition,fraud,vision,intent}.py` |
| 멀티모달 비전 | `src/agents/vision.py` |
| MCP | `src/mcp_integration/` |
| A2A 협업 | `src/a2a_integration/` |

---

## 프로젝트 구조

```
final_joonggo_agent/
├─ knowledge/        # RAG 지식문서 19종
├─ data/             # listings_cache(매물 캐시) · vectorstore(FAISS) · 컴포넌트 시세
├─ src/
│  ├─ config.py            # LLM/임베딩 provider 전환
│  ├─ tools/               # 플랫폼 수집 · 전처리 · 검색도구
│  ├─ rag/store.py         # FAISS 빌드/검색
│  ├─ agents/              # 시세·상태·사기·비전·의도 + orchestrator(LangGraph)
│  ├─ memory/              # 장기 메모리(이력·본 매물)
│  ├─ mcp_integration/     # MCP 서버/클라이언트
│  ├─ a2a_integration/     # A2A 감정 협업(호스트+전문 에이전트)
│  ├─ api/main.py          # FastAPI (MCP·A2A 자동 기동)
│  └─ ui/app.py            # Streamlit
├─ requirements.txt
└─ .env.example
```

> 포트 : FastAPI 8500 · Streamlit 8501 · MCP 8765 · A2A 10030/10031/10032
> (MCP·A2A는 백엔드 기동 시 자동 실행)

