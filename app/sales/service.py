import json
import time
from typing import Any, Dict, List, Optional
from google import genai
from loguru import logger

from app.core.config import get_app_settings
from app.sales.models import DocumentVerification

DEFAULT_VERIFICATION_SCHEMA = {
    "type": "object",
    "properties": {
        "is_valid_po_or_pi": {
            "type": "boolean",
            "description": "True if document is a valid Purchase Order (PO), Proforma Invoice (PI), or Sales Invoice."
        },
        "document_type": {
            "type": "string",
            "description": "e.g. PROFORMA_INVOICE, PURCHASE_ORDER, TAX_INVOICE, or UNKNOWN/IRRELEVANT"
        },
        "confidence_score": {
            "type": "number",
            "description": "Score from 0.0 to 1.0 reflecting visual clarity, readability, and data completeness."
        },
        "is_readable": {
            "type": "boolean",
            "description": "False if blurry, illegible, truncated, or unreadable."
        },
        "rejection_reason": {
            "type": "string",
            "description": "Clear explanation if document is rejected or confidence is below threshold."
        },
    },
    "required": ["is_valid_po_or_pi", "document_type", "confidence_score", "is_readable"],
}


class DynamicDocumentProcessor:
    """
    Generic, system-agnostic document processor.
    Accepts:
      - Document bytes (PDF / Image)
      - Dynamic schema (any JSON schema dict defining the caller's desired target model)
      - Dynamic context (instructions, mappings, company/store metadata)
    """

    def __init__(self):
        self.settings = get_app_settings()

    async def process_document_dynamic(
        self,
        *,
        file_bytes: bytes,
        target_schema: Dict[str, Any],
        context_instructions: Optional[str] = None,
        context_data: Optional[Dict[str, Any]] = None,
        mime_type: str = "application/pdf",
        confidence_threshold: float = 0.70,
    ) -> Dict[str, Any]:
        start_time = time.perf_counter()
        keys = self.settings.gemini_api_keys
        if not keys:
            raise ValueError("No Gemini API keys configured.")

        client = genai.Client(api_key=keys[0])
        models_to_try = self.settings.gemini_models_pool or ["gemini-3.5-flash-lite", "gemini-3.6-flash"]

        # Compose a unified schema: Verification Gatekeeper + Caller's Target Schema
        enveloped_schema = {
            "type": "object",
            "properties": {
                "verification": DEFAULT_VERIFICATION_SCHEMA,
                "data": target_schema,
            },
            "required": ["verification"],
        }

        # Build dynamic system instruction with caller's context
        system_instruction = (
            "You are an expert AI document analyzer and data extractor.\n\n"
            "STEP 1: VERIFY DOCUMENT AUTHENTICITY\n"
            "- Inspect the document thoroughly. Determine if it is a readable, legitimate document matching the expected task.\n"
            "- If it is blurry, illegible, or unrelated paperwork (e.g. shipping bills, irrelevant slips), set `is_valid_po_or_pi: false` "
            "and provide a concise `rejection_reason`.\n"
            f"- Assign `confidence_score` (0.0 to 1.0). If confidence < {confidence_threshold:.2f}, flag it.\n\n"
            "STEP 2: EXTRACT DATA EXACTLY MATCHING THE TARGET SCHEMA & CONTEXT\n"
            "- Extract all available fields matching the requested output schema.\n"
            "- Strictly respect any context rules, units, currency conventions, and mappings provided below."
        )

        prompt_parts = ["Analyze and extract data from this document per the provided target schema and context."]
        if context_instructions:
            prompt_parts.append(f"Additional Instructions:\n{context_instructions}")
        if context_data:
            prompt_parts.append(f"Caller Context / Injected Metadata:\n{json.dumps(context_data, indent=2)}")

        user_content = "\n\n".join(prompt_parts)

        raw_json_str = None
        last_error = None

        for model_name in models_to_try:
            try:
                response = await client.aio.models.generate_content(
                    model=model_name,
                    contents=[
                        genai.types.Part.from_bytes(data=file_bytes, mime_type=mime_type),
                        user_content,
                    ],
                    config={
                        "system_instruction": system_instruction,
                        "response_mime_type": "application/json",
                        "response_schema": enveloped_schema,
                        "temperature": 0.0,
                    },
                )
                raw_json_str = response.text
                if raw_json_str:
                    break
            except Exception as e:
                logger.warning(f"Model {model_name} failed: {e}. Trying fallback.")
                last_error = e

        if not raw_json_str:
            raise RuntimeError(f"All AI models in pool failed: {last_error}")

        parsed_json = json.loads(raw_json_str)
        verification_data = parsed_json.get("verification", {})
        verification = DocumentVerification.model_validate(verification_data)

        # Gatekeeper Check: Reject if invalid or below confidence threshold
        is_valid = verification.is_valid_po_or_pi and verification.confidence_score >= confidence_threshold
        status_val = "ACCEPTED" if is_valid else "REJECTED"

        if not is_valid and not verification.rejection_reason:
            verification.rejection_reason = (
                f"Document rejected: confidence score {verification.confidence_score:.2f} "
                f"below required threshold {confidence_threshold:.2f}."
            )

        extracted_data = parsed_json.get("data") if is_valid else None
        latency_ms = (time.perf_counter() - start_time) * 1000

        return {
            "status": status_val,
            "verification": verification.model_dump(),
            "data": extracted_data,
            "processing_time_ms": latency_ms,
        }
