from __future__ import annotations

import json
import os
from typing import Any

from dotenv import load_dotenv

load_dotenv()


class FeatherlessReasoner:
    """Wrapper for Featherless AI (OpenAI-compatible) with deterministic fallback."""

    def __init__(self) -> None:
        self.api_key = os.getenv("FEATHERLESS_API_KEY", "").strip()
        self.base_url = os.getenv("FEATHERLESS_BASE_URL", "https://api.featherless.ai/v1").strip()
        self.model = os.getenv("FEATHERLESS_MODEL", "meta-llama/Meta-Llama-3.1-8B-Instruct").strip()
        self._client = None

        if self.api_key and not self.api_key.startswith("your_"):
            try:
                from openai import OpenAI

                self._client = OpenAI(api_key=self.api_key, base_url=self.base_url)
            except Exception:
                self._client = None

    @property
    def is_live(self) -> bool:
        return self._client is not None

    def complete_json(self, system_prompt: str, user_prompt: str, fallback: dict[str, Any]) -> dict[str, Any]:
        """Call Featherless AI expecting JSON; fall back cleanly if offline or unconfigured."""
        if not self._client:
            return {**fallback, "reasoning_source": "deterministic_fallback"}

        try:
            response = self._client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.2,
                max_tokens=700,
            )
            raw = (response.choices[0].message.content or "").strip()
            if raw.startswith("```"):
                raw = raw.strip("`")
                if raw.startswith("json"):
                    raw = raw[4:].strip()
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                parsed["reasoning_source"] = f"featherless:{self.model}"
                return parsed
        except Exception:
            pass

        return {**fallback, "reasoning_source": "deterministic_fallback"}
