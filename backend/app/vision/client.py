"""The one interface to the vision model: `VisionClient.analyze(image, foods)` (spec section 6).

The model only names foods and estimates portions. It never gives nutrition values or verdicts.
"""

import base64
import json
import logging
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Protocol

from app.core.config import Settings, get_settings

logger = logging.getLogger("desiplate.vision")
TOOL_NAME = "report_foods"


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


def tool_schema() -> dict:
    """The response schema as a tool input schema (without the $schema and title keys)."""
    return {k: v for k, v in response_schema().items() if k not in {"$schema", "title"}}


def foods_listing(foods: list[AllowedFood]) -> str:
    lines = ["ALLOWED_FOODS (id | English name | Roman Urdu name | units):"]
    lines += [f"{f.code} | {f.name_en} | {f.name_roman} | {', '.join(f.units)}" for f in foods]
    return "\n".join(lines)


class AnthropicVisionClient:
    """Claude with image input. The answer is forced through the report_foods tool (D4.2)."""

    def __init__(self, settings: Settings, sdk_client: Any = None) -> None:
        self.model = settings.vision_model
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
            max_tokens=2000,
            system=[
                {"type": "text", "text": system_prompt()},
                # The food list is the same for every scan: cache it (D4.3).
                {
                    "type": "text",
                    "text": foods_listing(foods),
                    "cache_control": {"type": "ephemeral"},
                },
            ],
            tools=[
                {
                    "name": TOOL_NAME,
                    "description": "Report the foods and drinks seen in the meal photo.",
                    "input_schema": tool_schema(),
                }
            ],
            tool_choice={"type": "tool", "name": TOOL_NAME},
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
        for block in response.content:
            if getattr(block, "type", None) == "tool_use" and block.name == TOOL_NAME:
                return VisionReply(raw=block.input, model_name=model_name)
        text = " ".join(getattr(b, "text", "") for b in response.content)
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
