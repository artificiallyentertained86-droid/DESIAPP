"""The one interface to the vision model: `VisionClient.analyze(image, foods)` (spec section 6).

The model only names foods and estimates portions. It never gives nutrition values or verdicts.
"""

import base64
import copy
import json
import logging
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Protocol

from app.core.config import Settings, get_settings

logger = logging.getLogger("desiplate.vision")
# JSON Schema keywords the model's structured output does not accept (D8.18). Our own check
# (process.is_valid) still applies the full schema to every answer.
_UNSUPPORTED_FOR_MODEL = {
    "$schema",
    "title",
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "multipleOf",
    "maxItems",
    "minLength",
    "maxLength",
}


@dataclass(frozen=True)
class AllowedFood:
    code: str
    name_en: str
    name_roman: str
    units: tuple[str, ...]


@dataclass(frozen=True)
class VisionReply:
    raw: Any  # the model's answer: a dict when it followed the schema, anything otherwise
    model_name: str


class VisionClient(Protocol):
    def analyze(self, image_jpeg: bytes, foods: list[AllowedFood]) -> VisionReply: ...


@lru_cache
def system_prompt() -> str:
    return (get_settings().prompts_dir / "vision_system.txt").read_text(encoding="utf-8")


@lru_cache
def response_schema() -> dict:
    with (get_settings().schemas_dir / "vision_response.json").open(encoding="utf-8") as fh:
        return json.load(fh)


def _for_model(node):
    if isinstance(node, list):
        return [_for_model(n) for n in node]
    if not isinstance(node, dict):
        return node
    out = {k: _for_model(v) for k, v in node.items() if k not in _UNSUPPORTED_FOR_MODEL}
    if "enum" in out:
        # The model's schema check wants each enum under one plain type: a choice that may be
        # empty becomes "one of these strings, or null" (anyOf), never enum beside a type list.
        values = out.pop("enum")
        out.pop("type", None)
        words = [v for v in values if v is not None]
        choice = {"type": "string", "enum": words}
        if None in values:
            out["anyOf"] = [choice, {"type": "null"}]
        else:
            out.update(choice)
    if isinstance(out.get("properties"), dict):
        # Every field is asked for (optional ones may be null): no optional-field limits apply.
        out["required"] = list(out["properties"])
    return out


@lru_cache
def model_schema() -> dict:
    """The response schema in the form the model's JSON output accepts (D8.18)."""
    return _for_model(copy.deepcopy(response_schema()))


def foods_listing(foods: list[AllowedFood]) -> str:
    lines = ["ALLOWED_FOODS (id | English name | Roman Urdu name | units):"]
    lines += [f"{f.code} | {f.name_en} | {f.name_roman} | {', '.join(f.units)}" for f in foods]
    return "\n".join(lines)


class AnthropicVisionClient:
    """Claude with image input. The answer is JSON that follows the response schema (D8.18)."""

    def __init__(self, settings: Settings, sdk_client: Any = None) -> None:
        self.model = settings.vision_model
        self.effort = settings.vision_effort
        if sdk_client is None:
            import anthropic

            sdk_client = anthropic.Anthropic(
                api_key=settings.anthropic_api_key,
                timeout=settings.vision_timeout_seconds,
                max_retries=1,
            )
        self.sdk = sdk_client

    def analyze(self, image_jpeg: bytes, foods: list[AllowedFood]) -> VisionReply:
        response = self.sdk.messages.create(
            model=self.model,
            # Newer models think before answering; thinking counts towards max_tokens.
            max_tokens=8000,
            output_config={
                "format": {"type": "json_schema", "schema": model_schema()},
                "effort": self.effort,
            },
            system=[
                {"type": "text", "text": system_prompt()},
                # The food list is the same for every scan: cache it (D4.3).
                {
                    "type": "text",
                    "text": foods_listing(foods),
                    "cache_control": {"type": "ephemeral"},
                },
            ],
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/jpeg",
                                "data": base64.b64encode(image_jpeg).decode("ascii"),
                            },
                        },
                        {"type": "text", "text": "List the foods and drinks in this photo."},
                    ],
                }
            ],
        )
        model_name = getattr(response, "model", self.model)
        text = "".join(
            getattr(b, "text", "") for b in response.content if getattr(b, "type", None) == "text"
        )
        try:
            return VisionReply(raw=json.loads(text), model_name=model_name)
        except ValueError:
            # Not JSON (e.g. cut off at max_tokens): the caller's check rejects it and retries.
            return VisionReply(raw=text, model_name=model_name)


class FakeVisionClient:
    """Development only: the same plausible lunch for every photo. Refused in production."""

    REPLY = {
        "not_food": False,
        "items": [
            {
                "food_id": "roti_wheat",
                "portion_unit": "roti",
                "portion_count": 2,
                "grams_estimate": 80,
                "confidence": 0.9,
                "size_confidence": "medium",
            },
            {
                "food_id": "chicken_karahi",
                "portion_unit": "katori",
                "portion_count": 1,
                "grams_estimate": 180,
                "fat_level": "high",
                "confidence": 0.8,
                "size_confidence": "low",
            },
        ],
        "notes": "Fake vision client: the same answer for every photo.",
    }

    def analyze(self, image_jpeg: bytes, foods: list[AllowedFood]) -> VisionReply:
        return VisionReply(raw=json.loads(json.dumps(self.REPLY)), model_name="fake-vision")


@lru_cache
def _client(provider: str) -> VisionClient:
    if provider == "anthropic":
        return AnthropicVisionClient(get_settings())
    return FakeVisionClient()


def get_vision_client() -> VisionClient:
    """FastAPI dependency; tests replace it with a scripted fake."""
    return _client(get_settings().vision_provider)
