# 제출 전 체크리스트 (코드 외 — 마감 직전 처리)

자체 감사로 도출. 기능 코드는 완료 상태이며, 아래는 **제출 환경/보안/패키징** 항목.

## 🔴 보안 (필수)
- [ ] **제출물에서 `.env` 제외** (`.env.example`만 동봉). 폴더/zip 제출 시 `.gitignore`는 zip에 영향 없으므로 `.env`가 그대로 전달됨.
- [ ] **OpenAI 키 폐기·재발급** (`sk-proj-...` — 채팅 노출 이력).
- [ ] **AOAI 키 로테이션 요청** (사내 발급 키, 제출물 포함 시).

## 🟡 Azure(AOAI) 전환 — 채점은 사내망 AOAI
- [ ] `.env` 에서 `LLM_PROVIDER=azure` 로 전환 후 end-to-end 1회 구동.
- [ ] 채점 AOAI 콘솔에서 **실제 배포명** 확인 → `AOAI_DEPLOY_GPT4O`, `AOAI_DEPLOY_EMBED_3_LARGE` 맞춤 (배포명 ≠ 모델명일 수 있음).
- [ ] **`AOAI_API_VERSION`** 채점 환경 허용 버전 확인 (현재 기본 `2024-05-01-preview`).
- [ ] **`AOAI_ENDPOINT`** 가 채점 환경 엔드포인트인지 (현재 dev 하드코딩 — 로컬 외부망 403 가능).
- [ ] **RAG 인덱스 재빌드** on Azure: `python -m src.setup` (또는 `python -c "from src.rag.store import build_index; build_index()"`). 차원은 3072로 호환되나 임베딩 정합성·`data/vectorstore/` 누락 방지 위해 재빌드 권장.
  - 참고: `data/vectorstore/`가 `.gitignore`에 있음 → 제출 패키지에 **포함하거나 setup 먼저 실행** 안내.

## 🟢 패키징
- [ ] **requirements 핵심 버전 고정** (`pip freeze` 기반: langchain/langgraph/langchain-openai/langchain-mcp-adapters). 현재 a2a-sdk만 고정 → 재현성 위해 핀.
- [ ] **`data/listings_cache.json`** 에 데모 시나리오 매물(맥북·아이폰·조립PC 등) 충분히 포함 확인 — 외부망 차단 채점 환경의 유일한 데이터 소스.
- [ ] README 보강: MCP 8765 포트 명시 / playwright·실시간수집은 "선택"으로 구분 / "외부망 없으면 캐시로 데모" 안내.
- [ ] (선택) Dockerfile — 채점이 컨테이너 요구 시.

## 📊 산출물
- [ ] 기획서: 아키텍처/멀티에이전트 다이어그램(Mermaid 또는 이미지) — 현재 텍스트 구조도만.
- [ ] 데모 영상/캡처 (외부망·Playwright 차단 대비 — 로컬 시연 녹화).

## ✅ 이미 완료(코드)
- 동시성/파일경쟁 → 전역 락 + atomic write (`src/tools/jsonstore.py`)
- 손상 파일 폴백, 스캔 watch별 try(부분 성공)
- 전 카테고리 파싱(노트북·데스크탑·조립PC·폰·태블릿) + 부품가치 보정 + 최신 CPU/GPU
- 카테고리별 프롬프트/배터리점수/A2A 체크리스트
- RAG 19문서 (시세·상태·사기·정품·부품·최신모델·안전)
