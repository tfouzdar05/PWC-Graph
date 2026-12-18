"""Step 3: canonical medical entity resolution (brand / generic / RxNorm / ICD-10 -> one node ID)."""
import re

# canonical_id -> (type, canonical name, aliases)
ENTITIES = {
    "drug:warfarin": ("Drug", "Warfarin", ["warfarin", "coumadin", "warfarin sodium", "rxnorm:11289"]),
    "drug:rivaroxaban": ("Drug", "Rivaroxaban", ["rivaroxaban", "xarelto", "rxnorm:1114195"]),
    "drug:apixaban": ("Drug", "Apixaban", ["apixaban", "eliquis", "rxnorm:1364430"]),
    "drug:fluconazole": ("Drug", "Fluconazole", ["fluconazole", "diflucan"]),
    "drug:ketoconazole": ("Drug", "Ketoconazole", ["ketoconazole", "nizoral"]),
    "drug:amiodarone": ("Drug", "Amiodarone", ["amiodarone", "cordarone"]),
    "enzyme:cyp2c9": ("Enzyme", "CYP2C9", ["cyp2c9"]),
    "enzyme:cyp3a4": ("Enzyme", "CYP3A4", ["cyp3a4"]),
    "cond:ckd4": ("Condition", "CKD stage 4", ["ckd stage 4", "n18.4", "renal impairment (egfr<30)"]),
    "cond:afib": ("Condition", "Atrial fibrillation", ["atrial fibrillation", "i48.91"]),
    "cond:bleeding": ("Condition", "Active bleeding disorder", ["active bleeding disorders", "bleeding disorder"]),
    "code:cpt93793": ("BillingCode", "CPT 93793", ["cpt 93793"]),
    "phi:identifiers": ("DataClass", "PHI identifiers", ["patient names", "mrns", "ssns", "patient identifiers"]),
}
POLICY_RE = re.compile(r"\b(PA-\d+|BP-\d+|HIPAA-[\d.]+|DISHA-\d+)\b")

# longest alias first so "warfarin sodium" wins over "warfarin"
_ALIASES = sorted(((a, cid) for cid, (_, _, al) in ENTITIES.items() for a in al), key=lambda x: -len(x[0]))


def entity_type(cid: str) -> str:
    return "Policy" if cid.startswith("policy:") else ENTITIES[cid][0]


def entity_name(cid: str) -> str:
    return cid.split(":", 1)[1].upper() if cid.startswith("policy:") else ENTITIES[cid][1]


def find_entities(text: str) -> list:
    """Return canonical IDs in order of first appearance."""
    low = text.lower()
    hits = []  # (position, id)
    taken = [False] * len(low)
    for alias, cid in _ALIASES:
        for m in re.finditer(re.escape(alias), low):
            if any(taken[m.start():m.end()]):
                continue
            for i in range(m.start(), m.end()):
                taken[i] = True
            hits.append((m.start(), cid))
    for m in POLICY_RE.finditer(text):
        hits.append((m.start(), f"policy:{m.group(1).lower()}"))
    seen, out = set(), []
    for _, cid in sorted(hits):
        if cid not in seen:
            seen.add(cid)
            out.append(cid)
    return out


def resolve(mention: str):
    ids = find_entities(mention)
    return ids[0] if ids else None
