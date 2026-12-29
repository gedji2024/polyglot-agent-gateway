"""Settings read from the environment. Defaults match scripts/up.sh."""
import os
import pathlib

ROOT = pathlib.Path(os.environ.get("AGW_ROOT", pathlib.Path(__file__).resolve().parents[3]))
LLM_URL = os.environ.get("AGW_LLM_URL", "http://127.0.0.1:8080/v1")
LLM_MODEL = os.environ.get("AGW_LLM_MODEL", "qwen2.5-1.5b-instruct")
EMBED_URL = os.environ.get("AGW_EMBED_URL", "http://127.0.0.1:8081/v1")
EMBED_MODEL = os.environ.get("AGW_EMBED_MODEL", "bge-small-en-v1.5")
LIBRARIAN_URL = os.environ.get("AGW_LIBRARIAN_URL", "http://127.0.0.1:9900")
RETRIEVER = os.environ.get("AGW_RETRIEVER", "dense")  # dense or bm25
CACHE_DIR = pathlib.Path(os.environ.get("AGW_CACHE_DIR", ROOT / "run" / "cache"))

TOP_K = 4
TEMPERATURE = 0.0
SEED = 42
MAX_TOKENS = 120
LLM_TIMEOUT_S = 120.0
# The BGE model card asks for this prefix on queries, not on passages.
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
LOCAL_KEY = "not-needed"  # llama-server does not check keys
