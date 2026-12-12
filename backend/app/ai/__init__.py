"""The AI planner. Providers are swappable: Gemini (free tier), Claude, or a no-AI offline planner.

Pick one with PLANX_AI_PROVIDER, or leave it as "auto" to use whichever key is set.
"""

from functools import lru_cache

from ..config import get_settings
from .base import PlanDraft, PlanProvider, PlanRequest, PlannerError


@lru_cache
def get_provider() -> PlanProvider:
    s = get_settings()
    choice = s.ai_provider
    if choice == "auto":
        choice = "gemini" if s.gemini_key else "claude" if s.anthropic_key else "offline"
    if choice == "gemini":
        from .gemini import GeminiProvider

        return GeminiProvider(api_key=s.gemini_key, model=s.gemini_model)
    if choice == "claude":
        from .claude import ClaudeProvider

        return ClaudeProvider(api_key=s.anthropic_key, model=s.claude_model)
    from .offline import OfflineProvider

    return OfflineProvider()


__all__ = ["PlanDraft", "PlanProvider", "PlanRequest", "PlannerError", "get_provider"]
