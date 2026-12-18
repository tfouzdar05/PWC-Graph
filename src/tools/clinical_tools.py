"""LangChain typed @tool functions bound to the reasoning node."""
import re
from langchain_core.tools import tool
from ..config import HP
from ..ingestion import normalizer as N
from ..token_opt import pruning

_PHI = [
    (r"\b\d{3}-\d{2}-\d{4}\b", "[REDACTED-SSN]"),
    (r"\b(?:\+?\d{1,2}[\s.-]?)?\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}\b", "[REDACTED-PHONE]"),
    (r"\bMRN[:#\s-]*\d{5,}\b", "[REDACTED-MRN]"),
    (r"\b(?:DOB|date of birth)[:\s]*\d{1,4}[/-]\d{1,2}[/-]\d{1,4}\b", "[REDACTED-DOB]"),
    (r"\b[\w.+-]+@[\w-]+\.[\w.]+\b", "[REDACTED-EMAIL]"),
    (r"\b(?:Mr|Mrs|Ms|Dr|Patient)\.?\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\b", "[REDACTED-NAME]"),
]


@tool
def phi_redaction_scrubber(text: str) -> str:
    """Redact HIPAA/DISHA PHI (SSN, phone, MRN, DOB, email, person names) from text."""
    for pat, rep in _PHI:
        text = re.sub(pat, rep, text)
    return text


@tool
def multi_hop_subgraph_retriever(seed_entities: list, max_hops: int = 2) -> dict:
    """Traverse 1-3 hops from seed entities (names, brands or codes) and return pruned top-K triples."""
    from ..runtime import get_index
    idx = get_index()
    seeds = [s for x in seed_entities if (s := (x if x in idx.graph.nodes else N.resolve(x)))]
    raw = idx.graph.traverse(seeds, max_hops=max(1, min(3, max_hops)), top_k=10**6)
    kept = pruning.prune(raw, HP.top_k_edges)
    return {"seeds": seeds, "raw_edges": raw, "triples": kept, "stats": pruning.measure(raw, kept, idx.chunks)}


_CITE = re.compile(r"\[Source:\s*([^|\]]+?)\s*\|\s*([^\]]+?)\s*\]")


@tool
def citation_verifier(claim: str, subgraph_context: list) -> dict:
    """Verify every inline [Source: Doc_ID | Node/Edge_ID] in a claim exists in the retrieved subgraph."""
    allowed = {(pruning.doc_of(p), pruning.edge_id(e)) for e in subgraph_context for p in e["provenance"]}
    cites = _CITE.findall(claim)
    bad = [c for c in cites if c not in allowed]
    return {"supported": bool(cites) and not bad, "citations": len(cites), "unsupported": bad}
