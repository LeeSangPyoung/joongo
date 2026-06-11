"""
중앙 설정 — 로컬(OpenAI) ↔ 제출(Azure AOAI) 환경 토글.

.env 의 LLM_PROVIDER 한 줄로 전환:
  - openai : 로컬 개발 (OpenAI API). gpt-4o + text-embedding-3-large
  - azure  : 제출/사내망 (Azure AOAI). 같은 모델

코드 어디서든:
    from src.config import get_llm, get_embeddings
    llm = get_llm()
    emb = get_embeddings()
"""
import os
from dotenv import load_dotenv

load_dotenv()

PROVIDER = os.getenv("LLM_PROVIDER", "openai").lower()

# 모델명 (양쪽 provider 동일 — 결과 일관성)
CHAT_MODEL = os.getenv("CHAT_MODEL", "gpt-4o")
EMBED_MODEL = os.getenv("EMBED_MODEL", "text-embedding-3-large")


def get_llm(temperature: float = 0, model: str | None = None):
    """LangChain Chat 모델 반환 (provider 자동 전환). 429(속도제한) 자동 재시도 포함.
    model: OpenAI(로컬)일 때 모델 override (예: vision은 'gpt-4o'). Azure는 배포명 사용으로 무시."""
    if PROVIDER == "azure":
        from langchain_openai import AzureChatOpenAI
        return AzureChatOpenAI(
            azure_endpoint=os.environ["AOAI_ENDPOINT"],
            api_key=os.environ["AOAI_API_KEY"],
            azure_deployment=os.getenv("AOAI_DEPLOY_GPT4O", "gpt-4o"),
            api_version=os.getenv("AOAI_API_VERSION", "2024-05-01-preview"),
            temperature=temperature,
            max_retries=6,          # 429/일시오류 지수백오프 재시도
        )
    # 기본: OpenAI (로컬 개발). model 지정 시 그 모델 사용(없으면 CHAT_MODEL)
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(
        api_key=os.environ["OPENAI_API_KEY"],
        model=model or CHAT_MODEL,
        temperature=temperature,
        max_retries=6,              # TPM 저티어 대비 429 자동 재시도
    )


def get_embeddings():
    """LangChain 임베딩 모델 반환 (provider 자동 전환). 인덱스/쿼리 동일 모델 필수."""
    if PROVIDER == "azure":
        from langchain_openai import AzureOpenAIEmbeddings
        return AzureOpenAIEmbeddings(
            azure_endpoint=os.environ["AOAI_ENDPOINT"],
            api_key=os.environ["AOAI_API_KEY"],
            azure_deployment=os.getenv("AOAI_DEPLOY_EMBED_3_LARGE", "text-embedding-3-large"),
            api_version=os.getenv("AOAI_API_VERSION", "2024-05-01-preview"),
        )
    from langchain_openai import OpenAIEmbeddings
    return OpenAIEmbeddings(
        api_key=os.environ["OPENAI_API_KEY"],
        model=EMBED_MODEL,
    )


_LF_CALLBACKS = None


def get_callbacks():
    """Langfuse 관측(트레이싱) 콜백. 키 없으면 [] (graceful no-op)."""
    global _LF_CALLBACKS
    if _LF_CALLBACKS is not None:
        return _LF_CALLBACKS
    if not (os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")):
        _LF_CALLBACKS = []
        return _LF_CALLBACKS
    try:
        from langfuse import Langfuse
        from langfuse.langchain import CallbackHandler
        Langfuse(public_key=os.environ["LANGFUSE_PUBLIC_KEY"],
                 secret_key=os.environ["LANGFUSE_SECRET_KEY"],
                 host=os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com"))
        _LF_CALLBACKS = [CallbackHandler()]
        print("[langfuse] 트레이싱 활성화")
    except Exception as e:
        print(f"[langfuse] 비활성(무시): {type(e).__name__}: {e}")
        _LF_CALLBACKS = []
    return _LF_CALLBACKS


# 경로
import pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
KNOWLEDGE_DIR = ROOT / "knowledge"
VECTOR_DIR = DATA_DIR / "vectorstore"


if __name__ == "__main__":
    print("PROVIDER     =", PROVIDER)
    print("CHAT_MODEL   =", CHAT_MODEL)
    print("EMBED_MODEL  =", EMBED_MODEL)
    print("OK — config 로드 성공")
