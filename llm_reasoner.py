import os
import json
import logging
import openai
from models import Question, LLMAnswer
from typing import Optional

logger = logging.getLogger(__name__)


class LLMReasoner:
    """
    Uses OpenAI GPT to reason about quiz questions and select answers.

    Requires OPENAI_API_KEY environment variable.
    """

    SYSTEM_PROMPT = """You are a quiz-solving assistant. You will be given a multiple-choice question and must select the best answer.

IMPORTANT: You must respond with ONLY valid JSON in this exact format:
{
  "selected_option_index": <0-based index of best answer>,
  "confidence": <0.0 to 1.0>,
  "rationale_brief": "<1-2 sentence explanation>"
}

Rules:
- selected_option_index must be a valid index (0, 1, 2, or 3 for 4 options)
- confidence should reflect how certain you are (0.0 = guess, 1.0 = certain)
- rationale_brief should be concise
- Do NOT include any text outside the JSON object"""

    def __init__(self, model: str = "gpt-4o"):
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY environment variable not set")

        openai.api_key = api_key
        self.model = model

    def _build_user_prompt(self, question: Question) -> str:
        """Build the user prompt with the question and options."""
        options_text = "\n".join(
            f"{i}. {opt}" for i, opt in enumerate(question.options)
        )

        return f"""Question: {question.text}

Options:
{options_text}

Select the best answer. Respond with JSON only."""

    async def solve(self, question: Question, max_retries: int = 2) -> Optional[LLMAnswer]:
        """
        Send question to LLM and get structured answer.

        Args:
            question: The Question to solve
            max_retries: Number of retries on invalid response

        Returns:
            LLMAnswer if successful, None if failed
        """
        user_prompt = self._build_user_prompt(question)

        for attempt in range(max_retries + 1):
            try:
                logger.debug(f"Sending question to LLM (attempt {attempt + 1})")

                response = await openai.ChatCompletion.acreate(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": self.SYSTEM_PROMPT},
                        {"role": "user", "content": user_prompt}
                    ],
                    temperature=0.1,  # Low temperature for consistency
                    max_tokens=200
                )

                content = response.choices[0].message.content.strip()
                logger.debug(f"LLM response: {content}")

                # Parse JSON response
                answer = self._parse_response(content, len(question.options))
                if answer:
                    logger.info(
                        f"LLM selected option {answer.selected_option_index} "
                        f"(confidence: {answer.confidence:.2f})"
                    )
                    return answer

                logger.warning(f"Invalid response format, retrying...")

            except json.JSONDecodeError as e:
                logger.warning(f"JSON parse error: {e}")
            except Exception as e:
                logger.error(f"LLM API error: {e}")
                if attempt == max_retries:
                    raise

        logger.error("Failed to get valid response after retries")
        return None

    def _parse_response(self, content: str, num_options: int) -> Optional[LLMAnswer]:
        """Parse and validate the LLM response."""
        try:
            # Try to extract JSON from the response
            # Handle case where LLM wraps JSON in markdown code blocks
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            elif "```" in content:
                content = content.split("```")[1].split("```")[0]

            data = json.loads(content.strip())

            # Validate required fields
            index = data.get("selected_option_index")
            confidence = data.get("confidence", 0.5)
            rationale = data.get("rationale_brief", "")

            # Validate index bounds
            if not isinstance(index, int) or index < 0 or index >= num_options:
                logger.warning(f"Invalid option index: {index} (need 0-{num_options-1})")
                return None

            # Clamp confidence to valid range
            confidence = max(0.0, min(1.0, float(confidence)))

            return LLMAnswer(
                selected_option_index=index,
                confidence=confidence,
                rationale_brief=str(rationale)[:500]  # Limit length
            )

        except (json.JSONDecodeError, KeyError, TypeError) as e:
            logger.warning(f"Response parse error: {e}")
            return None
