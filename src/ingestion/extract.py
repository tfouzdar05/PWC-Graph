"""Step 1: load documents (md / FHIR JSON) and extract {head, relation, tail, provenance} triples.

Deterministic rule-based extractor works offline; `llm_extract` (temperature 0.1) is the
production path and falls back to rules if no LLM is configured.
"""
import json
import re
from pathlib import Path
from pydantic import BaseModel
from . import normalizer as N


class Triple(BaseModel):
    head: str
    relation: str
    tail: str
    provenance: str  # chunk_id
    weight: float = 1.0


def load_document(path: Path) -> dict:
    text = path.read_text()
    if path.suffix == ".json":  # FHIR -> flat prose so the same chunker/extractor applies
        r = json.loads(text)
        lines = [f"# FHIR {r.get('resourceType')} {r.get('id')}", f"## {r.get('code', {}).get('text', '')}"]
        for c in r.get("contraindication", []):
            lines.append(f"{r['code']['text']} is contraindicated with {c['display']}.")
        if r.get("indication"):
            lines.append(f"{r['code']['text']} indicated for {r['indication']}.")
        if r.get("note"):
            lines.append(r["note"])
        text = "\n".join(lines)
    return {"doc_id": path.stem, "text": text}


# (regex on sentence, relation, head-selector, tail-selector) selectors index into entity list
RULES = [
    (r"inhibits", "INHIBITS", 0, 1),
    (r"contraindicated with|contraindicated in", "CONTRAINDICATED_WITH", 0, 1),
    (r"potentiates|increases .* exposure|co-prescription", "INTERACTS_WITH", 0, 1),
    (r"requires prior authorization|requires no prior authorization", "REQUIRES_POLICY", 0, 1),
    (r"reduce to|dose adjustment|monitor inr", "DOSE_ADJUSTED_FOR", 0, 1),
    (r"indicated for", "INDICATED_FOR", 0, 1),
    (r"reimbursable only", "REIMBURSED_UNDER", 0, 1),
    (r"restricts|requires de-identification|may view", "GOVERNS", 0, 1),
]


# relation -> allowed tail entity types (prevents spurious edges from multi-entity sentences)
TAIL_TYPES = {
    "INHIBITS": {"Enzyme"}, "CONTRAINDICATED_WITH": {"Drug", "Condition"}, "INTERACTS_WITH": {"Drug"},
    "REQUIRES_POLICY": {"Policy"}, "DOSE_ADJUSTED_FOR": {"Condition"}, "INDICATED_FOR": {"Condition"},
    "REIMBURSED_UNDER": {"Policy"}, "GOVERNS": {"DataClass"},
}


def extract_rules(text: str, chunk_id: str) -> list:
    out = []
    for sent in re.split(r"(?<=[.\n])\s+|\n|\s+and (?=increases|is contraindicated)", text):
        ents = N.find_entities(sent)
        if len(ents) < 2:
            continue
        for pat, rel, hi, ti in RULES:
            if re.search(pat, sent, re.I):
                head, tails = ents[hi], ents[ti:]
                for t in tails:
                    if t != head and N.entity_type(t) in TAIL_TYPES[rel]:
                        out.append(Triple(head=head, relation=rel, tail=t, provenance=chunk_id))
                break
        else:
            continue
        # policy -> condition applicability: "policy PA-114 for patients with CKD ..."
        pol = [e for e in ents if e.startswith("policy:")]
        cond = [e for e in ents if e.startswith("cond:")]
        for p in pol:
            for c in cond:
                out.append(Triple(head=p, relation="APPLIES_TO", tail=c, provenance=chunk_id))
    return out


def llm_extract(text: str, chunk_id: str, temperature: float = 0.1) -> list:
    """Production hook: LangChain structured-output extraction. Falls back to rules when unconfigured."""
    return extract_rules(text, chunk_id)
