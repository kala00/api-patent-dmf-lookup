"""Ingredient and DMF-subject normalization for name-based joins.

Orange Book ingredients and DMF subjects have no CAS numbers, so matching is
by cleaned name. This module strips route codes, pharmacopeia tags, process
notes, and common abbreviations, then classifies leftover tokens so salt
forms stay distinct while hydrates, polymorphs, and process variants still
match the parent ingredient.
"""

from __future__ import annotations

import re
from typing import Iterable

# Salt / ester / counter-ion tokens. If a DMF subject adds one of these that
# the Orange Book ingredient does not already contain, the rows stay unmatched.
SALT_TOKENS = {
    "HYDROCHLORIDE",
    "HYDROBROMIDE",
    "DIHYDROCHLORIDE",
    "DIHYDROBROMIDE",
    "SODIUM",
    "DISODIUM",
    "TRISODIUM",
    "POTASSIUM",
    "DIPOTASSIUM",
    "CALCIUM",
    "MAGNESIUM",
    "ZINC",
    "ALUMINUM",
    "ALUMINIUM",
    "SULFATE",
    "SULPHATE",
    "BISULFATE",
    "PHOSPHATE",
    "DIPHOSPHATE",
    "ACETATE",
    "DIACETATE",
    "MALEATE",
    "MESYLATE",
    "MESILATE",
    "BESYLATE",
    "BESILATE",
    "TOSYLATE",
    "TARTRATE",
    "BITARTRATE",
    "CITRATE",
    "FUMARATE",
    "SUCCINATE",
    "BROMIDE",
    "CHLORIDE",
    "NITRATE",
    "LACTATE",
    "GLUCONATE",
    "MALATE",
    "PAMOATE",
    "CARBONATE",
    "BICARBONATE",
    "PROPIONATE",
    "DIPROPIONATE",
    "BENZOATE",
    "OXALATE",
    "STEARATE",
    "TROMETHAMINE",
    "MEGLUMINE",
    "POLISTIREX",
    "XINAFOATE",
    "FUROATE",
    "VALERATE",
    "ACETONIDE",
    "ENANTATE",
    "ENANTHATE",
    "DECANOATE",
    "PALMITATE",
    "UNDECYLENATE",
    "AXETIL",
    "PROXETIL",
    "PIVOXIL",
    "MEDOXOMIL",
    "CILEXETIL",
    "MOFETIL",
    "ETEXILATE",
    "ISOPROPYL",
    "HCL",
}

HYDRATE_TOKENS = {
    "MONOHYDRATE",
    "DIHYDRATE",
    "TRIHYDRATE",
    "TETRAHYDRATE",
    "HEMIHYDRATE",
    "SESQUIHYDRATE",
    "ANHYDROUS",
    "ANHYDRATE",
    "HYDRATE",
    "HYDRATED",
    "HEMIHYDRATED",
}

PHARMACOPEIA_TOKENS = {
    "USP",
    "NF",
    "EP",
    "JP",
    "BP",
    "IP",
    "PH",
    "EUR",
    "USPNF",
}

PROCESS_TOKENS = {
    "DRUG",
    "SUBSTANCE",
    "SUBSTANCES",
    "BULK",
    "NON",
    "STERILE",
    "NONSTERILE",
    "POWDER",
    "MICRONIZED",
    "MICRONISED",
    "AMORPHOUS",
    "CRYSTALLINE",
    "CRYSTAL",
    "FORM",
    "FORMS",
    "POLYMORPH",
    "POLYMORPHIC",
    "PROCESS",
    "ROUTE",
    "FREE",
    "BASE",
    "ENZYMATIC",
    "GRADE",
    "PURE",
    "PURIFIED",
    "API",
    "ACTIVE",
    "INGREDIENT",
    "MATERIAL",
    "RAW",
    "COMPACTED",
    "UNMICRONIZED",
    "UNMICRONISED",
    "MICRONISED",
    "COARSE",
    "FINE",
    "TYPE",
    "MODIFICATION",
    "MODIFIED",
    "ANHYDROUS",
    "PRODUCT",
    "CODE",
    "PHARMACEUTICAL",
    "INGREDIENTS",
    "METHOD",
    "METHODS",
    "ADVANCED",
    "SOLVATE",
    "SOLVATED",
    "ETHANOLATE",
    "METHANOLATE",
    "ACETONATE",
    "ISOPROPANOLATE",
    "PREMIX",
}

# Tokens that mark a Type II DMF as not a finished API drug substance.
NON_API_TOKENS = {
    "INTERMEDIATE",
    "INTERMEDIATES",
    "INTERMIDIATE",
    "PELLET",
    "PELLETS",
    "TABLET",
    "TABLETS",
    "GRANULE",
    "GRANULES",
    "CAPSULE",
    "CAPSULES",
    "MEDIA",
    "MEDIUM",
    "PREMIX",
    "BLEND",
    "BLENDS",
    "GRANULATION",
    "EXCIPIENT",
    "EXCIPIENTS",
    "IMPURITY",
    "IMPURITIES",
    "FRAGMENT",
    "FRAGMENTS",
    "FILM",
    "FILMS",
    "INJECTION",
    "SOLUTION",
    "SUSPENSION",
    "SYRUP",
    "CREAM",
    "OINTMENT",
    "GEL",
    "CULTURE",
    "CELLCULTURE",
    "RESIN",
    "BEADS",
    "BEAD",
    "PELLETIZED",
    "SIDECHAIN",
    "MAINCHAIN",
}

NON_API_PHRASES = (
    "SIDE CHAIN",
    "MAIN CHAIN",
    "CELL CULTURE",
    "CULTURE MEDIA",
    "CULTURE MEDIUM",
    "DC GRANULE",
    "DC GRANULES",
    "REFERENCE STANDARD",
    "DRUG PRODUCT",
    "FINISHED DOSAGE",
    "FOR FERMENTATION",
)

TYPO_MAP = {
    "SUBTANCE": "SUBSTANCE",
    "SUBSTACES": "SUBSTANCES",
    "ANYDROUS": "ANHYDROUS",
    "ANHYDROS": "ANHYDROUS",
    "INTERMIDIATE": "INTERMEDIATE",
    "INTERMEDATE": "INTERMEDIATE",
    "INTERMEDITE": "INTERMEDIATE",
    "MONOHYDRTE": "MONOHYDRATE",
    "HYDROCHLORID": "HYDROCHLORIDE",
    "HYDROCHLORDE": "HYDROCHLORIDE",
    "HYDROCHLORIE": "HYDROCHLORIDE",
    "HYDROCLORIDE": "HYDROCHLORIDE",
    "HYDROCHLORIDEUSP": "HYDROCHLORIDE USP",
    "MONOHYDRAT": "MONOHYDRATE",
    "ANHYDROUSUSP": "ANHYDROUS USP",
    "PHOSPHAT": "PHOSPHATE",
    "SULPHATE": "SULFATE",
    "MESILATE": "MESYLATE",
    "BESILATE": "BESYLATE",
}

ROUTE_RE = re.compile(
    r"""
    [\[\(\{]?\s*
    ROUTE
    (?:\s*CODE)?
    \s*[-:=]?\s*
    ["']?[A-Z0-9]{1,8}["']?
    \s*[\]\)\}]?
    """,
    re.VERBOSE,
)

PAREN_RE = re.compile(r"[\(\[\{][^\)\]\}]{0,80}[\)\]\}]")
PERCENT_RE = re.compile(r"\b\d+(?:\.\d+)?\s*%")
NON_ALNUM_RE = re.compile(r"[^A-Z0-9]+")
SPACE_RE = re.compile(r"\s+")
FORM_CODE_RE = re.compile(r"^(?:FORM)?[A-Z]?\d{0,3}[A-Z]{0,3}$")
PROCESS_CODE_RE = re.compile(r"^(?:PROCESS)?[A-Z0-9]{1,6}$")


def _upper(text: str) -> str:
    return (text or "").replace("\u00a0", " ").strip().upper()


def expand_abbreviations(text: str) -> str:
    text = _upper(text)
    text = re.sub(r"\bHCL\b", "HYDROCHLORIDE", text)
    text = re.sub(r"\bHBR\b", "HYDROBROMIDE", text)
    text = text.replace("NON-STERILE", "NON STERILE")
    text = text.replace("NON STERILE", "NON STERILE")
    text = text.replace("DRUG SUBSTANCE", "DRUG SUBSTANCE")
    for src, dst in TYPO_MAP.items():
        text = re.sub(rf"\b{src}\b", dst, text)
    return text


def strip_route_codes(text: str) -> str:
    text = ROUTE_RE.sub(" ", text)
    text = re.sub(r"\bROUTE\s*CODE\b", " ", text)
    text = re.sub(r"\bROUTE\s*[-:]?\s*[A-Z0-9]{1,8}\b", " ", text)
    return text


def strip_parentheticals(text: str) -> str:
    # Keep the inner text of parentheses so "SITAGLIPTIN PHOSPHATE (MONOHYDRATE)"
    # still exposes MONOHYDRATE as a hydrate token rather than disappearing.
    def _keep_inner(match: re.Match[str]) -> str:
        inner = match.group(0)[1:-1]
        return f" {inner} "

    prev = None
    while prev != text:
        prev = text
        text = PAREN_RE.sub(_keep_inner, text)
    return text


def tokenize(text: str) -> list[str]:
    text = expand_abbreviations(text)
    text = strip_route_codes(text)
    text = strip_parentheticals(text)
    text = PERCENT_RE.sub(" ", text)
    text = NON_ALNUM_RE.sub(" ", text)
    text = SPACE_RE.sub(" ", text).strip()
    tokens = [TYPO_MAP.get(tok, tok) for tok in text.split() if tok]
    # Drop isolated pharmacopeia tokens early so they never affect matching.
    return [tok for tok in tokens if tok not in PHARMACOPEIA_TOKENS]


def normalize_display(text: str) -> str:
    return SPACE_RE.sub(" ", _upper(text))


def slugify(name: str) -> str:
    slug = NON_ALNUM_RE.sub("-", _upper(name)).strip("-").lower()
    return slug or "unknown"


def parent_tokens(tokens: Iterable[str]) -> list[str]:
    toks = list(tokens)
    while toks and toks[-1] in SALT_TOKENS:
        toks.pop()
    return toks


def is_form_or_process_code(token: str) -> bool:
    if token in PROCESS_TOKENS or token in HYDRATE_TOKENS:
        return True
    if token.isdigit() and len(token) <= 4:
        return True
    if len(token) <= 3 and token.isalnum():
        return True
    if FORM_CODE_RE.match(token) and any(ch.isdigit() for ch in token):
        return True
    if token.startswith("FORM") or token.startswith("PROCESS"):
        return True
    if token.startswith("ROUTE"):
        return True
    return False


def classify_non_api(subject: str, ingredient_tokens: list[str] | None = None) -> str | None:
    """Return a short reason if the DMF subject looks like a non-API Type II entry."""
    raw = expand_abbreviations(subject)
    raw_spaced = NON_ALNUM_RE.sub(" ", raw)
    for phrase in NON_API_PHRASES:
        if phrase in raw_spaced:
            return phrase.title()
    tokens = tokenize(subject)
    ingredient_set = set(ingredient_tokens or [])
    for tok in tokens:
        if tok in NON_API_TOKENS and tok not in ingredient_set:
            # RESIN is part of some Orange Book ingredient names.
            if tok == "RESIN" and "RESIN" in ingredient_set:
                continue
            if tok in {"SOLUTION", "INJECTION", "SUSPENSION"} and tok in ingredient_set:
                continue
            return tok.title()
    if "INTERMEDIATE" in raw_spaced:
        return "Intermediate"
    return None


def leftover_is_compatible(leftover: list[str], ingredient_tokens: list[str]) -> bool:
    ingredient_set = set(ingredient_tokens)
    for tok in leftover:
        if tok in ingredient_set:
            continue
        if tok in SALT_TOKENS and tok not in ingredient_set:
            return False
        if tok in HYDRATE_TOKENS or tok in PROCESS_TOKENS or tok in PHARMACOPEIA_TOKENS:
            continue
        if tok in NON_API_TOKENS:
            continue
        if is_form_or_process_code(tok):
            continue
        # Unknown leftover words (chemical descriptors, plant codes) are allowed
        # only when short; long unknown tokens usually mean a different substance.
        if len(tok) <= 4:
            continue
        return False
    return True


def names_match_tokens(
    ing_tokens: list[str],
    sub_tokens: list[str],
    subject: str,
    non_api_reason: str | None = None,
    allow_parent_non_api: bool = True,
) -> tuple[bool, str]:
    """Return (matched, kind) where kind is 'api', 'non_api', or ''."""
    if not ing_tokens or not sub_tokens:
        return False, ""

    if non_api_reason is None:
        non_api_reason = classify_non_api(subject, ing_tokens)

    if sub_tokens == ing_tokens:
        return True, "non_api" if non_api_reason else "api"

    # Subject starts with the full ingredient name.
    if sub_tokens[: len(ing_tokens)] == ing_tokens:
        leftover = sub_tokens[len(ing_tokens) :]
        if leftover_is_compatible(leftover, ing_tokens):
            return True, "non_api" if non_api_reason else "api"

    # Ingredient starts with the subject (rare truncated DMF subjects).
    if ing_tokens[: len(sub_tokens)] == sub_tokens and len(sub_tokens) >= 1:
        leftover = ing_tokens[len(sub_tokens) :]
        if leftover and all(tok in HYDRATE_TOKENS or tok in PROCESS_TOKENS for tok in leftover):
            return True, "non_api" if non_api_reason else "api"

    # Phrase containment for messy intermediate subjects.
    ing_phrase = " ".join(ing_tokens)
    sub_phrase = " ".join(sub_tokens)
    if non_api_reason and ing_phrase in sub_phrase:
        return True, "non_api"

    # Ingredient appears later in the subject ("ACETOXY EMPAGLIFLOZIN").
    # Treat as related / non-API so it stays visible without counting as a holder.
    if ing_phrase in sub_phrase and sub_tokens[: len(ing_tokens)] != ing_tokens:
        idx = sub_phrase.find(ing_phrase)
        after = sub_phrase[idx + len(ing_phrase) :].strip().split()
        if leftover_is_compatible(after, ing_tokens):
            return True, "non_api"

    # Parent-molecule match for intermediates that omit the salt
    # ("ROSUVASTATIN INTERMEDIATE RSV01" vs ROSUVASTATIN CALCIUM).
    parent = parent_tokens(ing_tokens)
    if allow_parent_non_api and non_api_reason and parent and parent != ing_tokens:
        if sub_tokens[: len(parent)] == parent or " ".join(parent) in sub_phrase:
            leftover = sub_tokens[len(parent) :] if sub_tokens[: len(parent)] == parent else []
            extra_salts = [tok for tok in leftover if tok in SALT_TOKENS and tok not in ing_tokens]
            if not extra_salts:
                return True, "non_api"

    return False, ""


def names_match(ingredient: str, subject: str) -> tuple[bool, str]:
    """Return (matched, kind) where kind is 'api', 'non_api', or ''."""
    return names_match_tokens(tokenize(ingredient), tokenize(subject), subject)


def search_blob(name: str, aliases: Iterable[str]) -> str:
    parts = [normalize_display(name), *[normalize_display(a) for a in aliases]]
    tokens = []
    for part in parts:
        tokens.extend(tokenize(part))
        tokens.append(part)
    # Include HCL spelling so searches for "HCL" still hit hydrochloride salts.
    blob = " ".join(dict.fromkeys(tokens))
    if "HYDROCHLORIDE" in blob:
        blob += " HCL"
    return blob
