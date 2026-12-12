"""Anthropic Claude: the drop-in upgrade once planx earns money. Set PLANX_AI_PROVIDER=claude and ANTHROPIC_API_KEY."""

import anthropic

from .base import SYSTEM_PROMPT, PlanDraft, PlannerError, PlanRequest, build_user_prompt


class ClaudeProvider:
    name = "claude"

    def __init__(self, api_key: str, model: str):
        if not api_key:
            raise PlannerError("Claude is selected but ANTHROPIC_API_KEY is not set.")
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model

    def draft_plan(self, request: PlanRequest) -> PlanDraft:
        try:
            response = self.client.beta.messages.parse(
                model=self.model,
                max_tokens=16000,
                system=SYSTEM_PROMPT,
                output_config={"effort": "low"},  # a plan is a simple task; low effort keeps cost down
                # If a safety check declines, the API retries on a fallback model automatically.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                messages=[{"role": "user", "content": build_user_prompt(request)}],
                output_format=PlanDraft,
            )
        except anthropic.AuthenticationError as e:
            raise PlannerError("The Claude API key was rejected. Check ANTHROPIC_API_KEY.") from e
        except anthropic.RateLimitError as e:
            raise PlannerError("The AI is busy right now. Try again in a minute.") from e
        except (anthropic.APIStatusError, anthropic.APIConnectionError) as e:
            raise PlannerError("The AI service couldn't be reached. Please try again shortly.") from e
        if response.stop_reason == "refusal" or response.parsed_output is None:
            raise PlannerError("The AI couldn't make this plan. Try rewording your goal.")
        return response.parsed_output.cleaned()
