"""Bounded transport retries and local output validation for Gemini requests."""
import logging
import math
import random
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx
from google.genai import errors
from pydantic import BaseModel, ValidationError

logger = logging.getLogger(__name__)
REQUEST_TIMEOUT_MS = 20_000
MAX_ATTEMPTS = 3
MAX_RETRY_DELAY_SECONDS = 8.0
TRANSIENT_STATUS_CODES = {429, 500, 502, 503, 504}


class GeminiRequestError(RuntimeError):
    def __init__(
        self,
        category: str,
        status_code: int | None = None,
        model: str | None = None,
    ):
        super().__init__(f"Gemini request failed: {category}")
        self.category = category
        self.status_code = status_code
        self.model = model

class GeminiOutputError(ValueError):
    pass


def failure_category(exc: Exception) -> tuple[str, bool]:
    if isinstance(exc, (TimeoutError, httpx.TimeoutException)):
        return "timeout", True
    if isinstance(exc, httpx.TransportError):
        return "network", True
    if isinstance(exc, errors.APIError):
        if exc.code == 429:
            return "rate_limit", True
        if exc.code in TRANSIENT_STATUS_CODES:
            return "temporary_server", True
        return "permanent_api", False
    return "configuration_or_unexpected", False


def retry_after_seconds(exc: Exception) -> float | None:
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None)
    value = headers.get("retry-after") if headers is not None else None
    if not value:
        return None
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        try:
            seconds = (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds()
        except (TypeError, ValueError, OverflowError):
            return None
    return max(0.0, seconds) if math.isfinite(seconds) else None


def request_content(client_factory, *, model: str, contents, config,
                    output_schema: type[BaseModel] | None = None):
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = client_factory().models.generate_content(
                model=model, contents=contents, config=config,
            )
        except Exception as exc:
            category, retryable = failure_category(exc)
            delay = 0.5 * 2 ** (attempt - 1) + random.uniform(0, 0.25)
            retry_after = retry_after_seconds(exc)
            if retry_after is not None:
                delay = max(delay, retry_after)
            if retryable and attempt < MAX_ATTEMPTS and delay <= MAX_RETRY_DELAY_SECONDS:
                logger.warning("Gemini retry category=%s attempt=%d delay_seconds=%.2f", category, attempt, delay)
                time.sleep(delay)
                continue
            status_code = getattr(exc, "code", None)
            provider_message = getattr(exc, "message", None)

            if isinstance(provider_message, str):
                provider_message = provider_message[:500]
            else:
                provider_message = None
            if not isinstance(status_code, int):
                status_code = None

            logger.warning(
    "Gemini final failure category=%s attempts=%d status_code=%s model=%s provider_message=%s",
    category,
    attempt,
    status_code,
    model,
    provider_message,
)

            raise GeminiRequestError(
    category,
    status_code=status_code,
    model=model,
) from None
        try:
            if not response.text or not response.text.strip():
                raise GeminiOutputError("Empty Gemini response.")
            if output_schema is not None:
                output_schema.model_validate_json(response.text)
        except (ValidationError, GeminiOutputError):
            logger.warning("Gemini invalid response schema=%s", output_schema.__name__ if output_schema else "text")
            raise
        except Exception:
            logger.warning("Gemini response could not be read")
            raise GeminiOutputError("Unreadable Gemini response.") from None
        logger.info("Gemini request succeeded attempt=%d", attempt)
        return response
    raise GeminiRequestError("retry_exhausted")
