from app.lothal.models import (
    HealthAssessmentRequest,
    HealthReasonType,
    IsGoodForMeType,
)


def evaluate_deterministically(
    request: HealthAssessmentRequest,
) -> IsGoodForMeType | None:
    """
    Fast-path pre-check before calling the LLM.
    Returns:
        IsGoodForMeType if the request can be resolved deterministically without tokens.
        None if semantic/deep reasoning is required.
    """
    user = request.user_profile
    product = request.product_details

    has_allergens = bool(user.allergens)
    has_dietary = bool(user.dietary_preferences)
    has_medical = bool(user.medical_restrictions)

    # 1. FAST PATH: Empty user profile
    if not (has_allergens or has_dietary or has_medical):
        reasons = []
        if product.ingredients:
            first_few = [i.name for i in product.ingredients[:2]]
            reasons.append(
                HealthReasonType(
                    dimension="ingredient_flags",
                    message=f"Product contains {', '.join(first_few)}.",
                    confidence="HIGH",
                    severity="info",
                    sentiment="neutral",
                    detail="No user profile restrictions were provided; showing general ingredient composition.",
                    source="ingredient_list",
                )
            )

        reasons.append(
            HealthReasonType(
                dimension="nutrient_goals",
                message="General nutritional composition.",
                confidence="HIGH",
                severity="pass",
                sentiment="positive",
                detail="No personal health goals configured. Review nutritional label for daily values.",
                source="nutrition_label",
            )
        )

        return IsGoodForMeType(
            verdict=None,
            label="No specific dietary restrictions found in your profile.",
            tags=list(product.claims_and_agromarks),
            disclaimer="This assessment is based on the provided product information and your user profile. Please consult with a healthcare professional for personalized medical advice.",
            data_completeness="no_profile",
            reasons=reasons,
        )

    # 2. FAST PATH: Incomplete product data (no ingredients and no nutrients)
    has_ingredients = bool(product.ingredients)
    has_nutrients = product.nutrients_per_100 is not None

    if not has_ingredients and not has_nutrients:
        reasons = [
            HealthReasonType(
                dimension="ingredient_flags",
                message="Missing ingredient list",
                confidence="HIGH",
                severity="warning",
                sentiment="neutral",
                detail="The product ingredient list is missing, making it impossible to verify allergens or suitability.",
                source="ingredient_list",
            ),
            HealthReasonType(
                dimension="medical_restrictions" if has_medical else "nutrient_goals",
                message="Nutritional data unavailable",
                confidence="HIGH",
                severity="info",
                sentiment="neutral",
                detail="Nutritional information is not provided, which is required for a complete dietary evaluation.",
                source="nutrition_label",
            ),
        ]

        return IsGoodForMeType(
            verdict=None,
            label="Insufficient product information to determine safety.",
            tags=list(product.claims_and_agromarks),
            disclaimer="This assessment is based on provided data. Always check the physical product label for the most accurate and up-to-date ingredient information.",
            data_completeness="partial",
            reasons=reasons,
        )

    # 3. FAST PATH: Direct severe allergen conflict
    if has_allergens:
        for user_allergen in user.allergens:
            allergen_name = user_allergen.name.lower().strip()
            allergen_slug = user_allergen.slug.lower().strip()

            # Non-trace known allergen match
            for ka in product.known_allergens:
                ka_name = ka.name.lower().strip()
                if (
                    allergen_name in ka_name or ka_name in allergen_name
                ) and not ka.is_trace:
                    reasons = [
                        HealthReasonType(
                            dimension="allergens",
                            message=f"Contains {user_allergen.name.lower()}",
                            confidence="HIGH",
                            severity="error",
                            sentiment="negative",
                            detail=f"The product directly contains {ka.name}, which conflicts with your {user_allergen.name} allergy.",
                            source="known_allergens",
                        )
                    ]
                    return IsGoodForMeType(
                        verdict=False,
                        label=f"This product is unsafe due to the presence of {user_allergen.name.lower()}, which you are allergic to.",
                        tags=[f"Contains {ka.name}"]
                        + list(product.claims_and_agromarks),
                        disclaimer="This assessment is for informational purposes only and does not constitute medical advice. Always check the physical product label for the most current ingredient information.",
                        data_completeness="complete",
                        reasons=reasons,
                    )

            # Direct ingredient match
            for ing in product.ingredients:
                ing_name = ing.name.lower().strip()
                if allergen_name in ing_name or allergen_slug in ing_name:
                    reasons = [
                        HealthReasonType(
                            dimension="allergens",
                            message=f"Contains {user_allergen.name.lower()}",
                            confidence="HIGH",
                            severity="error",
                            sentiment="negative",
                            detail=f"The product contains {ing.name}, which directly conflicts with your {user_allergen.name} allergy.",
                            source="ingredient_list",
                        )
                    ]
                    return IsGoodForMeType(
                        verdict=False,
                        label=f"This product is unsafe due to the presence of {user_allergen.name.lower()}, which you are allergic to.",
                        tags=[f"Contains {user_allergen.name}"]
                        + list(product.claims_and_agromarks),
                        disclaimer="This assessment is for informational purposes only and does not constitute medical advice. Always check the physical product label for the most current ingredient information.",
                        data_completeness="complete",
                        reasons=reasons,
                    )

    return None


def evaluate_rule_based_fallback(
    request: HealthAssessmentRequest,
) -> IsGoodForMeType:
    """
    Comprehensive rule-based evaluation invoked when external AI model calls fail.
    Evaluates:
    - Trace & direct allergens
    - Strict dietary restrictions (e.g. vegan vs. milk/honey/gelatin)
    - Medical restrictions (e.g. diabetic sugar thresholds)
    - Compliant passes
    """
    user = request.user_profile
    product = request.product_details

    # Check if fast path resolves it first
    fast_path = evaluate_deterministically(request)
    if fast_path is not None:
        return fast_path

    reasons: list[HealthReasonType] = []
    tags: list[str] = list(product.claims_and_agromarks)
    has_conflict = False

    # Check Trace Allergens
    for user_allergen in user.allergens:
        allergen_name = user_allergen.name.lower().strip()
        for ka in product.known_allergens:
            ka_name = ka.name.lower().strip()
            if (allergen_name in ka_name or ka_name in allergen_name) and ka.is_trace:
                has_conflict = True
                reasons.append(
                    HealthReasonType(
                        dimension="allergens",
                        message=f"Traces of {user_allergen.name.lower()}",
                        confidence="HIGH",
                        severity="warning",
                        sentiment="negative",
                        detail=f"Product label indicates traces of {ka.name} which may trigger sensitivity.",
                        source="known_allergens",
                    )
                )

    # Check Dietary Preferences (e.g. Vegan, Vegetarian)
    non_vegan_items = [
        "milk",
        "dairy",
        "honey",
        "gelatin",
        "whey",
        "egg",
        "meat",
        "beef",
        "chicken",
        "fish",
    ]
    for pref in user.dietary_preferences:
        pref_slug = pref.slug.lower()
        if pref_slug in ["vegan", "plant-based"]:
            found_non_vegan = []
            for ing in product.ingredients:
                ing_lower = ing.name.lower()
                if any(nv in ing_lower for nv in non_vegan_items):
                    found_non_vegan.append(ing.name)
            if found_non_vegan:
                has_conflict = True
                reasons.append(
                    HealthReasonType(
                        dimension="dietary_preferences",
                        message=f"Contains animal-derived ingredients ({', '.join(found_non_vegan[:2])})",
                        confidence="HIGH",
                        severity="error",
                        sentiment="negative",
                        detail=f"Conflicts with strict {pref.name} preference.",
                        source="ingredient_list",
                    )
                )
        elif pref_slug in ["high-protein"]:
            protein_val = 0.0
            if product.nutrients_per_100 and product.nutrients_per_100.protein:
                protein_val = product.nutrients_per_100.protein.value
            if protein_val >= 15.0:
                reasons.append(
                    HealthReasonType(
                        dimension="dietary_preferences",
                        message=f"High protein content ({protein_val}g/100g)",
                        confidence="HIGH",
                        severity="pass",
                        sentiment="positive",
                        detail="Product complies with high protein preference.",
                        source="nutrition_label",
                    )
                )

    # Check Medical Restrictions (e.g. Diabetes, Hypertension)
    for med in user.medical_restrictions:
        med_slug = med.slug.lower()
        if "diabet" in med_slug:
            sugar_val = None
            if product.nutrients_per_100:
                if product.nutrients_per_100.sugar:
                    sugar_val = product.nutrients_per_100.sugar.value
                elif product.nutrients_per_100.added_sugar:
                    sugar_val = product.nutrients_per_100.added_sugar.value

            if sugar_val is not None and sugar_val > 10.0:
                has_conflict = True
                reasons.append(
                    HealthReasonType(
                        dimension="medical_restrictions",
                        message=f"High sugar content ({sugar_val}g/100g)",
                        confidence="HIGH",
                        severity="error",
                        sentiment="negative",
                        detail="High sugar content is unsuitable for diabetic management.",
                        source="nutrition_label",
                    )
                )
        elif "hypertension" in med_slug:
            sodium_val = None
            if product.nutrients_per_100 and product.nutrients_per_100.sodium:
                sodium_val = product.nutrients_per_100.sodium.value
            if sodium_val is not None and sodium_val <= 140.0:
                reasons.append(
                    HealthReasonType(
                        dimension="medical_restrictions",
                        message=f"Low sodium ({sodium_val}mg/100g)",
                        confidence="HIGH",
                        severity="pass",
                        sentiment="positive",
                        detail="Complies with low-sodium requirement for hypertension.",
                        source="nutrition_label",
                    )
                )

    if not reasons:
        reasons.append(
            HealthReasonType(
                dimension="ingredient_flags",
                message="Ingredients comply with profile.",
                confidence="MEDIUM",
                severity="pass",
                sentiment="positive",
                detail="No direct conflicts or restricted ingredients identified.",
                source="ingredient_list",
            )
        )

    verdict = not has_conflict
    label = (
        "This product aligns with your profile based on rule evaluation."
        if verdict
        else "This product contains ingredients or nutrients that conflict with your profile."
    )

    return IsGoodForMeType(
        verdict=verdict,
        label=label,
        tags=tags,
        disclaimer="This assessment was generated using deterministic health rules. Always check the physical product label.",
        data_completeness="complete",
        reasons=reasons,
    )


__all__ = ["evaluate_deterministically", "evaluate_rule_based_fallback"]
