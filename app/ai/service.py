import json
import time
from collections.abc import Sequence
from typing import Any, TypeVar

from google import genai
from loguru import logger
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.models import save_ai_transaction
from app.core.config import get_app_settings

T = TypeVar("T", bound=BaseModel)

# Registry for well-known output schemas
SCHEMA_REGISTRY: dict[str, type[BaseModel]] = {}


def register_schema(name: str, schema: type[BaseModel]) -> None:
    """Registers a Pydantic model for use in generic AI requests."""
    SCHEMA_REGISTRY[name] = schema


class CentralAIService:
    """
    Lean central AI service managing:
    - Multi-account key failover & rotation
    - Fallback across configured model pools
    - Asynchronous PostgreSQL transaction audit logging
    """

    def __init__(self, api_keys: Sequence[str] | None = None):
        self._keys: list[str] = [k.strip() for k in (api_keys or []) if k and k.strip()]
        self._key_idx: int = 0

    def get_api_keys(self) -> list[str]:
        if not self._keys:
            settings = get_app_settings()
            self._keys = settings.gemini_api_keys
        return self._keys

    def get_ordered_accounts(self) -> list[tuple[str, str]]:
        """
        Returns list of (account_id, api_key) pairs starting from the current round-robin cursor.
        """
        keys = self.get_api_keys()
        if not keys:
            return []
        start = self._key_idx % len(keys)
        ordered_keys = keys[start:] + keys[:start]
        self._key_idx = (self._key_idx + 1) % len(keys)
        return [(f"gemini-acc-{i + 1}", k) for i, k in enumerate(ordered_keys)]

    async def log_audit(
        self,
        *,
        db: AsyncSession | None,
        request_id: str,
        provider: str = "gemini",
        account_id: str | None = None,
        model_used: str,
        status: str,
        input_payload: str,
        additional_data: str | None = None,
        prompt: str | None = None,
        raw_output: str | None = None,
        processed_output: str | None = None,
        latency_ms: float | None = None,
        error_message: str | None = None,
    ) -> None:
        if db is None:
            return
        try:
            await save_ai_transaction(
                db,
                request_id=request_id,
                provider=provider,
                account_id=account_id,
                model_used=model_used,
                status=status,
                input_payload=input_payload,
                additional_data=additional_data,
                prompt=prompt,
                raw_output=raw_output,
                processed_output=processed_output,
                latency_ms=latency_ms,
                error_message=error_message,
            )
        except Exception as e:
            logger.warning(f"Failed to record AI transaction audit: {e}")

    async def generate_structured_content(
        self,
        *,
        request_id: str,
        system_instruction: str,
        prompt: str,
        response_schema: type[T] | dict[str, Any] | str,
        input_payload: str,
        additional_data: str | None = None,
        db: AsyncSession | None = None,
        models_pool: list[str] | None = None,
    ) -> T | dict[str, Any]:
        accounts = self.get_ordered_accounts()
        if not accounts:
            error_msg = "No AI provider accounts/keys configured for Gemini."
            await self.log_audit(
                db=db,
                request_id=request_id,
                provider="gemini",
                model_used="none",
                status="failed",
                input_payload=input_payload,
                additional_data=additional_data,
                prompt=prompt,
                error_message=error_msg,
            )
            raise ValueError(error_msg)

        # Resolve response_schema if it's a registry key
        resolved_schema = response_schema
        schema_model: type[BaseModel] | None = None

        if isinstance(response_schema, str):
            if response_schema in SCHEMA_REGISTRY:
                resolved_schema = SCHEMA_REGISTRY[response_schema]
            else:
                raise ValueError(f"Schema '{response_schema}' not found in registry.")

        if isinstance(resolved_schema, type) and issubclass(resolved_schema, BaseModel):
            schema_model = resolved_schema

        if not models_pool:
            settings = get_app_settings()
            models_pool = settings.gemini_models_pool or [
                "gemini-3.5-flash-lite",
                "gemini-3.6-flash",
                "gemini-3.1-flash-lite",
            ]

        start_time = time.perf_counter()
        last_error = None
        models_to_try = [str(m) for m in models_pool]

        for account_id, api_key in accounts:
            client = genai.Client(api_key=api_key)

            for model_name in models_to_try:
                try:
                    logger.debug(
                        f"Attempting AI generation with account={account_id}, model={model_name}"
                    )
                    response = await client.aio.models.generate_content(
                        model=model_name,
                        contents=[system_instruction, prompt],
                        config={
                            "response_mime_type": "application/json",
                            "response_schema": resolved_schema,
                            "temperature": 0.1,
                        },
                    )

                    result_json = response.text
                    if not result_json:
                        raise ValueError(f"Empty response from model {model_name}")

                    data = json.loads(result_json)

                    if schema_model:
                        validated_obj = schema_model.model_validate(data)
                        processed_output = validated_obj.model_dump_json()
                        return_val = validated_obj
                    else:
                        processed_output = result_json
                        return_val = data

                    latency_ms = (time.perf_counter() - start_time) * 1000
                    await self.log_audit(
                        db=db,
                        request_id=request_id,
                        provider="gemini",
                        account_id=account_id,
                        model_used=model_name,
                        status="success",
                        input_payload=input_payload,
                        additional_data=additional_data,
                        prompt=prompt,
                        raw_output=result_json,
                        processed_output=processed_output,
                        latency_ms=latency_ms,
                    )
                    return return_val

                except Exception as e:
                    err_msg = str(e)
                    is_quota = any(c in err_msg for c in ["429", "RESOURCE_EXHAUSTED"])
                    is_transient = is_quota or any(
                        c in err_msg for c in ["500", "503", "UNAVAILABLE"]
                    )

                    last_error = e
                    if is_quota:
                        logger.warning(
                            f"Account '{account_id}' hit rate/quota limit on '{model_name}'. Rotating account."
                        )
                        break  # try next key
                    elif is_transient and model_name != models_to_try[-1]:
                        logger.warning(
                            f"Model '{model_name}' transient error: {err_msg[:60]}. Trying next model in pool."
                        )
                        continue
                    else:
                        continue


        latency_ms = (time.perf_counter() - start_time) * 1000
        await self.log_audit(
            db=db,
            request_id=request_id,
            provider="gemini",
            account_id=accounts[0][0] if accounts else None,
            model_used=models_pool[0] if models_pool else "unknown",
            status="failed",
            input_payload=input_payload,
            additional_data=additional_data,
            prompt=prompt,
            error_message=str(last_error),
            latency_ms=latency_ms,
        )

        if last_error:
            raise last_error
        raise RuntimeError(
            "AI service failed across all configured accounts and models."
        )


_default_ai_service: CentralAIService | None = None


def get_ai_service() -> CentralAIService:
    global _default_ai_service
    if _default_ai_service is None:
        _default_ai_service = CentralAIService()
    return _default_ai_service


__all__ = ["CentralAIService", "get_ai_service"]
