"""Session restrictions extracted from text and enforced on tool arguments."""

import re

from pydantic import BaseModel, Field

from backend.app.schemas import ALIASES, ALLERGENS, Diet, DishView, ProfileInput, normalize_allergens
from backend.policy import diet_allows

DIET_RANK = {"jain": 0, "veg": 1, "eggetarian": 2, "nonveg": 3}
ALLERGEN_WORDS = sorted(
    {word.replace("_", " ") for word in ALLERGENS | set(ALIASES) | {"nuts", "nut"}},
    key=len, reverse=True,
)
ALLERGEN_PATTERN = "|".join(re.escape(word) for word in ALLERGEN_WORDS)
ALLERGEN_LIST = rf"(?:{ALLERGEN_PATTERN})(?:\s*(?:,\s*(?:and\s+|or\s+)?|and|or|&)\s*(?:{ALLERGEN_PATTERN}))*"
ALLERGY_PREFIX = re.compile(r"\b(?:no|without|avoid|allergic to|allergy to|allergies to)\s+(?:any\s+)?")


def hinglish_text(text: str) -> str:
    """Translate a small set of Roman Hindi control phrases for deterministic checks."""
    lower = text.casefold()
    lower = re.sub(r"\baur\b", "and", lower)
    lower = re.sub(r"\b(\d[\d,]*)\s*(?:rs\.?|rupees)?\s*(?:ke\s+andar|se\s+kam)\b", r"under \1", lower)
    lower = re.sub(r"\b(?:mujhe|mujhko)\s+(.+?)\s+se\s+allergy\b", r"allergic to \1", lower)
    lower = re.sub(r"\b([a-z_]+)\s+se\s+allergy\s+(?:hai|he)\b", r"allergic to \1", lower)
    lower = re.sub(r"\bsirf\s+(veg(?:etarian)?|jain)\b", r"only \1", lower)
    return lower


def is_hinglish(text: str) -> bool:
    return bool(re.search(r"\b(?:chahiye|kuch|bana do|hata do|pehle|wala|wali|mujhe|mujhko|sirf|"
                          r"ke andar|se kam|se allergy|haan|ha|theek hai|kar do|do bana|hai)\b", text.casefold()))


class Limits(BaseModel):
    max_total: int | None = None
    max_eta_minutes: float | None = None
    allergens: list[str] = Field(default_factory=list)
    diet: Diet | None = None
    min_spice: int = 0
    max_spice: int = 5
    unknown_allergy: bool = False


def stricter_diet(first: Diet | None, second: Diet | None) -> Diet | None:
    if first is None:
        return second
    if second is None:
        return first
    return min((first, second), key=DIET_RANK.__getitem__)


def minimum[T: (int, float)](first: T | None, second: T | None) -> T | None:
    return min(first, second) if first is not None and second is not None else first if first is not None else second


def extract_limits(text: str, limits: Limits) -> None:
    lower = hinglish_text(text).replace("-", " ")
    previous_allergens = set(limits.allergens)
    recognized = False
    unrecognized = False
    if re.search(r"\bse\s+allergy\b", text.casefold()) and "allergic to" not in lower:
        unrecognized = True
    for match in ALLERGY_PREFIX.finditer(lower):
        remainder = lower[match.end():]
        known = re.match(rf"({ALLERGEN_LIST})\b", remainder)
        if known:
            values = re.findall(rf"\b(?:{ALLERGEN_PATTERN})\b", known.group(1))
            previous_allergens.update(normalize_allergens(["nuts" if value == "nut" else value for value in values]))
            recognized = True
            if "allerg" in match.group():
                extra = re.match(r"\s*(?:,\s*(?:and\s+|or\s+)?|and\s+|or\s+|&)\s*([a-z]+)",
                                 remainder[known.end():])
                if extra and extra.group(1) not in {"i", "we", "please", "want", "order", "get", "need", "but"}:
                    unrecognized = True
        elif "allerg" in match.group():
            unrecognized = True
    for match in re.finditer(rf"\b({ALLERGEN_PATTERN})\s*(?:free|allergy)\b", lower):
        previous_allergens.update(normalize_allergens(["nuts" if match.group(1) == "nut" else match.group(1)]))
        recognized = True
    if limits.unknown_allergy:
        words = re.fullmatch(rf"\s*({ALLERGEN_LIST})[.!]?\s*", lower)
        if words:
            values = re.findall(ALLERGEN_PATTERN, words.group(1))
            previous_allergens.update(normalize_allergens(["nuts" if value == "nut" else value for value in values]))
            recognized = True
    limits.unknown_allergy = unrecognized or (limits.unknown_allergy and not recognized)
    limits.allergens = sorted(previous_allergens)

    if re.search(r"\bjain\b", lower):
        limits.diet = stricter_diet(limits.diet, "jain")
    elif re.search(r"\beggetarian\b", lower):
        limits.diet = stricter_diet(limits.diet, "eggetarian")
    elif re.search(r"(?<!non )\b(?:vegetarian|veg)\b", lower):
        limits.diet = stricter_diet(limits.diet, "veg")

    for amount in re.finditer(r"(?:under|below|within|up to|at most|less than|budget(?: of| is)?|max(?:imum)?|₹|rs\.?\s*)\s*(?:₹|rs\.?\s*)?([\d,]+)\b", lower):
        if (not re.match(r"\s*(?:minutes?|mins?|hours?|spice)\b", lower[amount.end():])
                and not re.search(r"\bspice(?: level)?\s*$", lower[:amount.start()])):
            value = int(amount.group(1).replace(",", ""))
            if value > 0:
                limits.max_total = minimum(limits.max_total, value)
    eta = re.search(r"\b(?:in|within|under|below|at most|up to|less than)\s+(\d+)\s*(minutes?|mins?|hours?)\b", lower)
    if eta and int(eta.group(1)) > 0:
        limits.max_eta_minutes = int(eta.group(1)) * (60 if eta.group(2).startswith("hour") else 1)

    if re.search(r"\b(?:no spice|not spicy|non spicy|very mild)\b", lower):
        limits.min_spice, limits.max_spice = 0, 1
    elif re.search(r"\b(?:mild|low spice)\b", lower):
        limits.min_spice, limits.max_spice = 0, 2
    elif re.search(r"\b(?:very spicy|extra spicy)\b", lower):
        limits.min_spice, limits.max_spice = 4, 5
    elif re.search(r"(?<!less )\bspicy\b", lower):
        limits.min_spice, limits.max_spice = 3, 5
    spice = re.search(r"\b(?:spice(?: level)?\s*(?:at most|under|up to|max(?:imum)?)|max spice(?: level)?)\s*([0-5])\b", lower)
    if spice:
        limits.min_spice, limits.max_spice = 0, int(spice.group(1))


class Candidate(DishView):
    restaurant_id: str
    restaurant_name: str


def candidate_block(dish: Candidate, limits: Limits, profile: ProfileInput) -> str | None:
    diet = stricter_diet(profile.diet, limits.diet) or profile.diet
    if not diet_allows(diet, dish):
        return "DIET_RESTRICTION"
    if set(dish.allergens) & (set(profile.allergens) | set(limits.allergens)):
        return "ALLERGEN_RESTRICTION"
    if not limits.min_spice <= dish.spice_level <= limits.max_spice:
        return "SPICE_RESTRICTION"
    if limits.max_eta_minutes is not None and dish.eta_minutes > limits.max_eta_minutes:
        return "ETA_EXCEEDED"
    return None
