"""Google Gemini. The free tier needs only a Google account (no card), which keeps planx free to run at the start.

Note: on Gemini's free tier, Google may use prompts to improve its products. Move to the paid tier or Claude
once planx has paying users.
"""

from google import genai
from google.genai import errors, types
from pydantic import ValidationError

from .base import SYSTEM_PROMPT, PlanDraft, PlannerError, PlanRequest, build_user_prompt


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, model: str):
        if not api_key:
            raise PlannerError("Gemini is selected but PLANX_GEMINI_API_KEY is not set.")
        self.client = genai.Client(api_key=api_key)
        self.model = model

    def draft_plan(self, request: PlanRequest) -> PlanDraft:
        try:
            response = self.client.models.generate_content(
                model=self.model,
                contents=build_user_prompt(request),
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    response_mime_type="application/json",
                    response_json_schema=PlanDraft.model_json_schema(),
                    max_output_tokens=8000,
                ),
            )
        except errors.ClientError as e:
            if e.code == 429:
                raise PlannerError("The free AI quota is used up for now. Try again in a minute.") from e
            if e.code in (401, 403):
                raise PlannerError("The Gemini API key was rejected. Check PLANX_GEMINI_API_KEY.") from e
            raise PlannerError("The AI couldn't make this plan. Try rewording your goal.") from e
        except errors.ServerError as e:
            raise PlannerError("The AI service is busy. Please try again shortly.") from e
        try:
            return PlanDraft.model_validate_json(response.text or "").cleaned()
        except ValidationError as e:
            raise PlannerError("The AI returned a plan planx couldn't read. Please try again.") from e
