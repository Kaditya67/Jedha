from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# ---------------------------------------------------------
# INPUT MODELS
# ---------------------------------------------------------


class NameSlugPair(BaseModel):
    name: str
    slug: str


class UserProfile(BaseModel):
    allergens: list[NameSlugPair] = Field(default_factory=list)
    dietary_preferences: list[NameSlugPair] = Field(default_factory=list)
    medical_restrictions: list[NameSlugPair] = Field(default_factory=list)


class IngredientItem(BaseModel):
    name: str
    percentage: float | None = None
    is_sub_ingredient: bool = False


class NutrientValue(BaseModel):
    value: float
    unit: str


class NutrientInfo(BaseModel):
    energy: NutrientValue | None = None
    protein: NutrientValue | None = None
    total_fat: NutrientValue | None = Field(default=None, alias="total fat")
    carbohydrates: NutrientValue | None = None
    sugar: NutrientValue | None = None
    added_sugar: NutrientValue | None = Field(default=None, alias="added sugar")
    sodium: NutrientValue | None = None

    model_config = ConfigDict(populate_by_name=True)


class KnownAllergen(BaseModel):
    name: str
    is_trace: bool = False


class ProductDetails(BaseModel):
    barcode: str | None = None
    name: str
    description: str | None = None
    how_to_use: str | None = None
    brand: str | None = None
    category: str | None = None
    serving_size: float | None = None
    size_unit: str | None = None
    glycemic_load: float | None = None
    diabetic_status: str | None = None
    ingredients: list[IngredientItem] = Field(default_factory=list)
    nutrients_per_100: NutrientInfo | None = None
    known_allergens: list[KnownAllergen] = Field(default_factory=list)
    claims_and_agromarks: list[str] = Field(default_factory=list)


class HealthAssessmentRequest(BaseModel):
    request_id: str
    user_profile: UserProfile
    product_details: ProductDetails
    rules: list[str] | None = Field(
        default=None,
        description="Optional list of specific rules or criteria for flagging (e.g. 'Diabetic: max sugar 10g/100g')",
    )


# ---------------------------------------------------------
# OUTPUT MODELS (STRICT)
# ---------------------------------------------------------


class HealthReasonType(BaseModel):
    dimension: str = Field(
        description="Which area this finding belongs to (e.g., 'allergens', 'dietary_preferences', 'medical_restrictions', 'nutrient_goals', 'ingredient_flags')"
    )
    message: str = Field(description="Short UI summary of the finding")
    confidence: Literal["HIGH", "MEDIUM", "LOW"]
    severity: Literal["pass", "warning", "error", "info"]
    sentiment: Literal["positive", "neutral", "negative"]
    detail: str = Field(description="Deeper explanation for the expanded UI card")
    source: str = Field(
        description="Where the AI found this (e.g., 'ingredient_list', 'nutrition_label', 'agromark')"
    )


class IsGoodForMeType(BaseModel):
    verdict: bool | None = Field(
        description="true = SAFE, false = UNSAFE, null = NO_PROFILE / INSUFFICIENT_DATA"
    )
    label: str = Field(description="The main summary sentence shown in the UI")
    tags: list[str] = Field(
        description="Short highlight chips (e.g., 'High Protein', 'Vegan')"
    )
    disclaimer: str = Field(description="Legal/safety notice")
    data_completeness: Literal["complete", "partial", "no_profile"]
    reasons: list[HealthReasonType]
