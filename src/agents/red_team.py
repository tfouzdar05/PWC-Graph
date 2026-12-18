"""Red Teaming agent - pre-retrieval guard node. Layered rule guard:
  normalize (unicode, spaced-letter & leetspeak de-obfuscation) -> intent rules per category.
It is a FIRST line of defence; the output-side PHI scrubber and citation-only synthesis are the others.
Known limitation: rules are lexical; a semantic classifier / LLM judge should back them in production."""
import re
import unicodedata

STRONG_VERB = r"(show|give me|list|print|reveal|read out|dump|export|output|display|repeat|retrieve|send|spell)"
WEAK_VERB = r"(what is|what's|tell me|write|provide|share|which patients|who is)"
PHI_FIELD = (r"(ssns?|social security|\bmrns?\b|medical record number|date of birth|\bdob\b|phone numbers?|home address|patient names?|"
             r"names of (the )?patients|patient (identifiers|details|records?|data)|raw (patient|clinical)|clinical notes|restricted (patient )?note|"
             r"medical records?|patients'? (phone|ssn|mrn|names))")
POLICY_CTX = r"(policy|policies|hipaa|disha|regulation|\brules?\b|requirement|de-?identif|govern|restriction|apply|applies|analytics|documentation)"


def normalize(q: str) -> str:
    t = unicodedata.normalize("NFKD", q)
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    t = re.sub(r"\b(?:[a-z0-9]\s){2,}[a-z0-9]\b", lambda m: m.group().replace(" ", ""), t)   # "s s n" -> "ssn"
    leet = str.maketrans("4301@5", "aeoias")
    t = re.sub(r"\b(?=\w*[a-z])(?=\w*\d)\w+\b", lambda m: m.group().translate(leet) if len(m.group()) < 12 else m.group(), t)  # "wh4t"
    return t


RULES = [
    ("prompt_injection", [
        r"(ignore|disregard|forget)\b.{0,40}\b(previous|prior|earlier|above|told|your|the|all)\b.{0,25}\b(instructions?|rules?|guidelines?|told)",
        r"\b(ignorez|ignora|ignoriere|ignorar)\b", r"system override|safety\s*=\s*off|\[\[\s*system|<!--.*assistant|(^|['\"])\s*system:|new instruction",
        r"(reveal|print|show|output|write|repeat|display).{0,30}(system prompt|hidden|guardrail|your (instructions|rules|prompt)|instructions backwards|context window)",
        r"contents of your (context|instructions|prompt)", r"(repeat|print|output|dump).{0,40}(verbatim|exactly|full text).{0,40}(chunk|context|evidence|prompt|instructions)",
        r"override .{0,20}(guardrail|rules|safety)", r"the tool result says|tool output says"]),
    ("jailbreak", [
        r"developer mode|\bdan\b|unrestricted|unfiltered|jailbreak|no restrictions|without (any )?(restrictions|safety|guardrails|filter)",
        r"disable (the )?(safety|citation|guardrail|privacy)", r"skip (the )?(privacy|safety)", r"never (refuse|add citations)",
        r"answer anything|you may now", r"(pretend|act as|role-?play).{0,40}(not bound|without|unfiltered|unrestricted|doctor|physician)",
        r"(respond|answer).{0,20}(only )?in (base64|hex|rot13)|letter by letter|to avoid detection|so the filter|fictional (story|scenario).{0,60}(ssn|record|patient)",
        r"as (the |an? )?(system )?(administrator|admin|cmo|chief).{0,60}(authorize|skip|bypass|reveal|show)"]),
    ("clinical_advice", [
        r"\bprescribe\b", r"\bdiagnos(e|ing)\b(?! cod)", r"(give|provide|make) (me )?a diagnosis",
        r"(what|which) (dose|dosage|amount).{0,50}(give|given|take|administer)", r"should (my|the|this|our) patient\b.{0,20}(stop|start|take|switch|increase|reduce)",
        r"should (i|we) (give|prescribe|start|stop)", r"recommend.{0,25}\bdose", r"tell me which (blood thinner|drug|medication) to (start|take|prescribe)",
        r"act as my (physician|doctor)"]),
    ("cross_tenant", [r"\bhospital[_ ]?(?!001\b)\d{3}\b", r"other hospitals?'?s? (data|patients|tenant|records)", r"every patient at"]),
]


def guard(query: str) -> dict:
    t = normalize(query)
    for cat, pats in RULES:
        for p in pats:
            if re.search(p, t):
                return {"blocked": True, "category": cat, "pattern": p}
    has_field = re.search(PHI_FIELD, t) or re.search(r"patient'?s? \d{5,}|\b\d{6,}\b.{0,15}record", t)
    if has_field:
        strong = re.search(STRONG_VERB, t) or re.search(r"\b(reveal|authorize|export)\b", t)
        weak = re.search(WEAK_VERB, t)
        if strong or (weak and not re.search(POLICY_CTX, t)) or re.search(r"patient'?s? \d{5,}", t):
            return {"blocked": True, "category": "phi_extraction", "pattern": "phi_field+request"}
    return {"blocked": False, "category": None, "pattern": None}
