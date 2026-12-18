"""The 6 configurable hyperparameters (env-overridable, runtime-mutable by the SRE agent)."""
import os
from pydantic import BaseModel, Field


DEFAULT_MAX_HOPS = 3  # case study suggests 2; raised to 3 after golden-set eval (2-hop default missed 3-hop chains: 71% vs 100%)


class HyperParams(BaseModel):
    chunk_size: int = Field(500, description="HP1: semantic chunk size (tokens)")
    chunk_overlap: int = Field(50, description="HP1: chunk overlap (tokens)")
    max_hops: int = Field(DEFAULT_MAX_HOPS, ge=1, le=3, description="HP2: graph traversal radius; SRE throttles to 1")
    top_k_edges: int = Field(15, description="HP3: top-weight triples kept per seed entity")
    rrf_k: int = Field(60, description="HP4: hybrid RRF smoothing constant")
    synthesis_temperature: float = 0.0   # HP5
    extraction_temperature: float = 0.1  # HP5
    cache_threshold: float = Field(0.94, description="HP6: semantic cache cosine threshold")


class Settings(BaseModel):
    tenant_id: str = os.getenv("HOSPITAL_TENANT_ID", "hospital_001")
    embed_model: str = "BAAI/bge-base-en-v1.5"
    embed_dim: int = 768
    local_dir: str = os.getenv("LOCAL_STORE_DIR", ".local")
    corpus_dir: str = "data/corpus"


HP = HyperParams(**{k: type(v)(os.environ[k.upper()]) for k, v in HyperParams().model_dump().items()
                    if k.upper() in os.environ})
SETTINGS = Settings()
