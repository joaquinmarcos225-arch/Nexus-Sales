from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import MarketScope, OfferingKind
from app.services.campaign_market import normalize_market_scope
from app.services.product_offering import normalize_offering_kind


class ProductInterpretRequest(BaseModel):
    """Texto largo (pegado o .txt); se resume vía IA antes de persistir."""

    document_text: str = Field(min_length=40, max_length=500_000)


class ProductInterpretRootRequest(BaseModel):
    """Alias de entrada para clientes que llaman `POST /products/interpret`."""

    company_id: int = Field(ge=1)
    raw_text: str = Field(min_length=40, max_length=500_000)


class ProductInterpretRead(BaseModel):
    suggested_name: str
    description: str
    value_proposition: str
    target_notes: str
    benefits: str = ""
    pain_points: str = ""
    objections: str = ""
    recommended_tone: str = ""
    use_cases: str = ""


class ProductDocumentExtractRead(BaseModel):
    text: str
    filename: str
    format: str
    chars: int


class ProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str = ""
    value_proposition: str = ""
    target_notes: str = ""
    market_scope: MarketScope = Field(default=MarketScope.b2b)
    offering_kind: OfferingKind

    @field_validator("market_scope", mode="before")
    @classmethod
    def _normalize_scope(cls, v):
        if v is None or v == "":
            return MarketScope.b2b
        if isinstance(v, MarketScope):
            return v
        return MarketScope(normalize_market_scope(str(v)))

    @field_validator("offering_kind", mode="before")
    @classmethod
    def _normalize_offering(cls, v):
        if v is None or v == "":
            raise ValueError("Elegí si la oferta es producto, servicio o patrocinio.")
        return normalize_offering_kind(v)


class ProductUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    value_proposition: str | None = None
    target_notes: str | None = None
    is_active: bool | None = None
    market_scope: MarketScope | None = None
    offering_kind: OfferingKind | None = None

    @field_validator("market_scope", mode="before")
    @classmethod
    def _normalize_scope_optional(cls, v):
        if v is None or v == "":
            return None
        if isinstance(v, MarketScope):
            return v
        return MarketScope(normalize_market_scope(str(v)))

    @field_validator("offering_kind", mode="before")
    @classmethod
    def _normalize_offering_optional(cls, v):
        if v is None or v == "":
            return None
        return normalize_offering_kind(v)


class ProductRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    name: str
    description: str
    value_proposition: str
    target_notes: str
    market_scope: MarketScope = MarketScope.b2b
    offering_kind: OfferingKind = OfferingKind.product
    created_at: datetime
    is_active: bool

    @field_validator("market_scope", mode="before")
    @classmethod
    def _coerce_scope(cls, v):
        if v is None or v == "":
            return MarketScope.b2b
        if isinstance(v, MarketScope):
            return v
        return MarketScope(normalize_market_scope(str(v)))

    @field_validator("offering_kind", mode="before")
    @classmethod
    def _coerce_offering(cls, v):
        if v is None or v == "":
            return OfferingKind.product
        if isinstance(v, OfferingKind):
            return v
        return normalize_offering_kind(v)
