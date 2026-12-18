"""Step 2: entity-aware semantic chunking (500 tok / 50 overlap), header-preserving, table-safe,
with bi-directional chunk <-> entity pointers."""
import re
from pydantic import BaseModel
from ..config import HP
from . import tokenizer as T, normalizer as N


class Chunk(BaseModel):
    chunk_id: str
    doc_id: str
    section: str
    text: str
    n_tokens: int
    entity_ids: list = []


def _sections(text: str):
    section, buf = "", []
    for line in text.splitlines():
        if line.startswith("#"):
            if buf:
                yield section, buf
            section, buf = line.lstrip("# ").strip(), []
        else:
            buf.append(line)
    if buf:
        yield section, buf


def _blocks(lines: list) -> list:
    """Paragraph blocks; contiguous table rows and a trailing 'Warning:' line stay with their table."""
    blocks, cur = [], []
    for ln in lines:
        if not ln.strip():
            if cur:
                blocks.append("\n".join(cur)); cur = []
        elif cur and not (ln.startswith("|") and cur[-1].startswith("|")) and \
                not ln.lower().startswith("warning") and not cur[-1].startswith("|"):
            blocks.append("\n".join(cur)); cur = [ln]
        else:
            cur.append(ln)
    if cur:
        blocks.append("\n".join(cur))
    return blocks


def chunk_document(doc: dict, size: int = None, overlap: int = None) -> list:
    size, overlap = size or HP.chunk_size, HP.chunk_overlap if overlap is None else overlap
    chunks, n = [], 0
    for section, lines in _sections(doc["text"]):
        bodies, cur, cur_tok = [], [], 0
        for b in _blocks(lines):
            bt = T.encode(b)
            if len(bt) > size:  # oversized single block: hard window split
                if cur:
                    bodies.append("\n".join(cur)); cur, cur_tok = [], 0
                step = size - overlap
                bodies += [T.decode(bt[i:i + size]) for i in range(0, len(bt), step)]
            elif cur_tok + len(bt) > size:
                bodies.append("\n".join(cur)); cur, cur_tok = [b], len(bt)
            else:
                cur.append(b); cur_tok += len(bt)
        if cur:
            bodies.append("\n".join(cur))
        prev_tail = ""
        for body in bodies:
            text = f"[{doc['doc_id']} > {section}]\n" + (prev_tail + body)
            cid = f"{doc['doc_id']}#c{n}"; n += 1
            chunks.append(Chunk(chunk_id=cid, doc_id=doc["doc_id"], section=section, text=text,
                                n_tokens=T.count_tokens(text), entity_ids=N.find_entities(text)))
            prev_tail = T.decode(T.encode(body)[-overlap:]) + " " if overlap else ""
    return chunks
