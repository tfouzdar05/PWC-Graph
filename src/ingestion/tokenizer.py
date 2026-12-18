"""Sub-word tokenization for strict context budgeting (tiktoken; regex fallback offline)."""
import re

try:
    import tiktoken
    _enc = tiktoken.get_encoding("cl100k_base")
except Exception:  # offline / not installed
    _enc = None


def encode(text: str) -> list:
    return _enc.encode(text) if _enc else re.findall(r"\s*\S+", text)


def decode(tokens: list) -> str:
    return _enc.decode(tokens) if _enc else "".join(tokens)


def count_tokens(text: str) -> int:
    return len(encode(text))
