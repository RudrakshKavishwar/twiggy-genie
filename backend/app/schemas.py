import re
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


Phone = str


def normalize_phone(value: str) -> str:
    compact = re.sub(r"[\s()-]", "", value)
    if compact.startswith("+91"):
        compact = compact[3:]
    elif compact.startswith("91") and len(compact) == 12:
        compact = compact[2:]
    if not re.fullmatch(r"[6-9]\d{9}", compact):
        raise ValueError("Phone must be a valid Indian 10-digit number")
    return compact


class OTPRequest(Input):
    phone: str
    purpose: Literal["signup", "login", "reset_pin"]

    @field_validator("phone")
    @classmethod
    def phone_number(cls, value: str) -> str:
        return normalize_phone(value)


class PhoneOnly(Input):
    phone: str

    @field_validator("phone")
    @classmethod
    def phone_number(cls, value: str) -> str:
        return normalize_phone(value)


class OTPVerify(Input):
    challenge_id: str = Field(min_length=1, max_length=64)
    otp: str = Field(min_length=6, max_length=6, pattern=r"^[0-9]{6}$")


class OTPResponse(BaseModel):
    challenge_id: str
    expires_at: float
    demo: bool = False
    demo_otp: str | None = None


class OTPVerified(BaseModel):
    challenge_id: str
    verified: bool = True
    registered: bool | None = None


class PhoneSignup(Input):
    phone: str
    challenge_id: str = Field(min_length=1, max_length=64)
    pin: str = Field(min_length=6, max_length=6, pattern=r"^[0-9]{6}$")
    name: str = Field(min_length=1, max_length=120)
    profile: ProfileInput

    @field_validator("phone")
    @classmethod
    def phone_number(cls, value: str) -> str:
        return normalize_phone(value)


class PhoneLogin(Input):
    phone: str
    challenge_id: str = Field(min_length=1, max_length=64)
    pin: str = Field(min_length=6, max_length=6, pattern=r"^[0-9]{6}$")

    @field_validator("phone")
    @classmethod
    def phone_number(cls, value: str) -> str:
        return normalize_phone(value)


class PhoneOTPLogin(Input):
    phone: str
    challenge_id: str = Field(min_length=1, max_length=64)

    @field_validator("phone")
    @classmethod
    def phone_number(cls, value: str) -> str:
        return normalize_phone(value)


class PinSetup(PhoneLogin):
    pass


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


class CartChange(Input):
    dish_id: str = Field(min_length=1, max_length=32)
    quantity: int = Field(strict=True)
    mode: Literal["add", "set"] = "add"
    replace_cart: bool = Field(default=False, strict=True)


class PreviewInput(Input):
    max_total: int | None = Field(default=None, gt=0, strict=True)
    max_eta_minutes: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    exclude_allergens: list[str] = Field(default_factory=list)

    @field_validator("exclude_allergens")
    @classmethod
    def allergens_alias(cls, value: list[str]) -> list[str]:
        return normalize_allergens(value)


class PlaceInput(Input):
    confirmation_id: str = Field(min_length=1, max_length=128)
    high_value_confirmed: bool = Field(default=False, strict=True)


class AddressView(BaseModel):
    city: str
    lat: float
    lng: float


class CartItemView(BaseModel):
    dish_id: str
    name: str
    price: int
    spice_level: int
    quantity: int
    subtotal: int
    blocked_reason: str | None = None


class CartView(BaseModel):
    restaurant_id: str | None
    restaurant_name: str | None
    items: list[CartItemView]
    total: int
    eta_minutes: float | None
    address: AddressView
    warning: str | None = None


class PreviewResponse(BaseModel):
    confirmation_id: str
    summary: CartView
    expires_at: float
    requires_high_value_confirmation: bool
    budget_warning: str | None = None


OrderStatus = Literal["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"]


class OrderItemView(BaseModel):
    dish_id: str
    name: str
    price: int
    quantity: int
    subtotal: int


class EventView(BaseModel):
    status: OrderStatus
    timestamp: float


class OrderView(BaseModel):
    order_id: str
    restaurant_id: str
    items: list[OrderItemView]
    total: int
    address: AddressView
    status: OrderStatus
    placed_at: float
    cancelled_at: float | None
    events: list[EventView]
