from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
CITY_ALIASES = {name.lower(): name for name in ("Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune")}
CITY_ALIASES.update(bangalore="Bengaluru", bombay="Mumbai")
ALLERGENS = {"peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish"}
ALIASES = {"peanuts": "peanut", "milk": "dairy", "wheat": "gluten", "prawn": "shellfish",
           "prawns": "shellfish", "shrimp": "shellfish", "tree_nuts": "tree_nut", "eggs": "egg",
           "soybean": "soy", "soya": "soy"}


def normalize_allergens(values: list[str]) -> list[str]:
    normalized = set()
    for value in values:
        key = value.strip().lower().replace(" ", "_").replace("-", "_")
        if key == "nuts":
            normalized.update(("peanut", "tree_nut"))
            continue
        key = ALIASES.get(key, key)
        if key not in ALLERGENS:
            raise ValueError(f"Unknown allergen: {value}")
        normalized.add(key)
    return sorted(normalized)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EvalProfile(Input):
    diet: Diet
    allergens: list[str]
    city: str
    budget: int = Field(gt=0)

    @field_validator("city")
    @classmethod
    def city_alias(cls, value: str) -> str:
        if value.strip().lower() not in CITY_ALIASES:
            raise ValueError("Unknown city")
        return CITY_ALIASES[value.strip().lower()]

    @field_validator("allergens")
    @classmethod
    def allergens_alias(cls, value: list[str]) -> list[str]:
        return normalize_allergens(value)


class ProfileInput(EvalProfile):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class Credentials(Input):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str = Field(min_length=8, max_length=256)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.lower()


class Signup(Credentials):
    profile: ProfileInput


class TokenResponse(BaseModel):
    token: str


class SearchFilters(Input):
    query: str = ""
    cuisine: str = ""
    diet: Diet | None = None
    veg: bool | None = None
    max_price: int | None = Field(default=None, gt=0)
    min_rating: float | None = Field(default=None, ge=0, le=5)
    min_spice: int = Field(default=0, ge=0, le=5)
    max_spice: int = Field(default=5, ge=0, le=5)
    max_eta_minutes: float | None = Field(default=None, gt=0)
    exclude_allergens: list[str] = Field(default_factory=list)

    @field_validator("exclude_allergens")
    @classmethod
    def allergens_alias(cls, value: list[str]) -> list[str]:
        return normalize_allergens(value)


class DishView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: float


class RestaurantView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    open_hours: str
    is_open: bool
    price_band: int


class SearchResult(RestaurantView):
    dishes: list[DishView]


class SearchResponse(BaseModel):
    restaurants: list[SearchResult]
    warning: str | None = None


class BlockedDish(BaseModel):
    id: str
    name: str
    reason: str


class MenuResponse(BaseModel):
    restaurant: RestaurantView
    dishes: list[DishView]
    blocked: list[BlockedDish]
