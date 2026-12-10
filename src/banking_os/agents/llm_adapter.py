"""Pluggable LLM Synthesis Adapter.

Enterprise Pattern:
    - Decouples business agents from any single LLM vendor.
    - Supports Google Gemini (`google-genai` SDK), OpenAI REST API, or zero-cost
      deterministic offline mode when running without external API keys.
    - All numeric facts and citations are pre-computed by deterministic tools
      and passed as strictly grounded context.
"""

from __future__ import annotations

import json
from typing import Any

from banking_os.config import settings
from banking_os.governance.security import mask_pii_text


class LLMAdapter:
    """Single clean interface for synthesizing Copilot responses."""

    def active_mode(self) -> str:
        pref = settings.llm_provider.lower()
        if pref == "mock":
            return "deterministic_offline"
        if pref in ("auto", "gemini") and settings.gemini_api_key:
            return f"gemini:{settings.gemini_model}"
        if pref in ("auto", "openai") and settings.openai_api_key:
            return f"openai:{settings.openai_model}"
        if pref in ("auto", "ollama") and settings.ollama_model:
            return f"ollama:{settings.ollama_model}"
        return "deterministic_offline"

    def synthesize(
        self,
        system_prompt: str,
        user_prompt: str,
        grounded_context: dict[str, Any],
        fallback_response: str,
    ) -> tuple[str, str]:
        """Return `(response_text, llm_mode_used)`."""
        mode = self.active_mode()
        if mode == "deterministic_offline":
            return fallback_response, mode

        safe_prompt = mask_pii_text(user_prompt)
        safe_context = mask_pii_text(json.dumps(grounded_context, default=str)[:12000])
        full_prompt = (
            f"{system_prompt}\n\n"
            f"STRICT RULE: Use ONLY the numbers, customer metrics, and policy citations "
            f"provided in GROUNDED_DATA below. Never invent AED amounts, rates, or policies. "
            f"Preserve exact citation tags like [POL-CBUAE-001 § ...].\n\n"
            f"USER QUESTION:\n{safe_prompt}\n\n"
            f"GROUNDED_DATA:\n{safe_context}"
        )

        if mode.startswith("gemini:"):
            try:
                from google import genai

                client = genai.Client(api_key=settings.gemini_api_key)
                resp = client.models.generate_content(
                    model=settings.gemini_model,
                    contents=full_prompt,
                )
                if resp.text:
                    return resp.text.strip(), mode
            except Exception:
                # Graceful enterprise degradation: never break RM workflow if external API fails
                return fallback_response, "deterministic_fallback_on_error"

        if mode.startswith("openai:"):
            try:
                import httpx

                base = settings.openai_base_url.rstrip("/")
                resp = httpx.post(
                    f"{base}/chat/completions",
                    headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                    json={
                        "model": settings.openai_model,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": full_prompt},
                        ],
                        "temperature": 0.1,
                    },
                    timeout=20.0,
                )
                resp.raise_for_status()
                text = resp.json()["choices"][0]["message"]["content"]
                if text:
                    return text.strip(), mode
            except Exception:
                return fallback_response, "deterministic_fallback_on_error"

        if mode.startswith("ollama:"):
            try:
                import httpx

                base = settings.ollama_base_url.rstrip("/")
                resp = httpx.post(
                    f"{base}/api/chat",
                    json={
                        "model": settings.ollama_model,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": full_prompt},
                        ],
                        "stream": False,
                    },
                    timeout=30.0,
                )
                resp.raise_for_status()
                text = resp.json().get("message", {}).get("content", "")
                if text:
                    return text.strip(), mode
            except Exception:
                return fallback_response, "deterministic_fallback_on_error"

        return fallback_response, "deterministic_offline"


llm_adapter = LLMAdapter()
