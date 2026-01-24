from playwright.async_api import Page
from models import Question
from typing import Optional, Tuple
import logging
import re

logger = logging.getLogger(__name__)


class BeckerAdapter:
    """
    Site adapter for Becker CPE Learning (cpelearning.becker.com).

    Handles question extraction and interaction for Becker's final exam format.
    """

    # CSS Selectors based on data-qa-label attributes
    SELECTORS = {
        "question_text": 'h3[data-qa-label="course-player-quiz-question-text"]',
        "question_number": 'span[data-qa-label="final-exam-question-number"]',
        "options_container": 'div[data-qa-label="course-player-quiz-option"]',
        "next_button": 'button[data-qa-label="final-exam-next-question-button"]',
        "submit_button": 'button[data-qa-label="final-exam-submit-answer-button"]',
        "exit_button": 'button[data-qa-label="final-exam-exit-button"]',
        "answered_count": 'span[data-qa-label="final-exam-question-navigation-answered"]',
    }

    def __init__(self, page: Page):
        self.page = page

    async def detect_quiz_page(self) -> bool:
        """Check if the current page is a Becker quiz page."""
        try:
            question_elem = await self.page.query_selector(self.SELECTORS["question_text"])
            return question_elem is not None
        except Exception as e:
            logger.warning(f"Error detecting quiz page: {e}")
            return False

    async def get_progress(self) -> Tuple[int, int]:
        """
        Get current progress (current_question, total_questions).

        Parses text like "QUESTION 3 OF 20".
        """
        try:
            elem = await self.page.query_selector(self.SELECTORS["question_number"])
            if elem:
                text = await elem.inner_text()
                # Parse "QUESTION 3 OF 20"
                match = re.search(r"QUESTION\s+(\d+)\s+OF\s+(\d+)", text, re.IGNORECASE)
                if match:
                    current = int(match.group(1))
                    total = int(match.group(2))
                    return current, total
        except Exception as e:
            logger.warning(f"Error getting progress: {e}")
        return 0, 0

    async def extract_question(self) -> Optional[Question]:
        """Extract the current question and its options from the page."""
        try:
            # Get question text
            question_elem = await self.page.query_selector(self.SELECTORS["question_text"])
            if not question_elem:
                logger.error("Question element not found")
                return None

            # Get all text content including nested <p> tags
            question_text = await question_elem.inner_text()
            question_text = question_text.strip()

            # Get options
            option_elements = await self.page.query_selector_all(self.SELECTORS["options_container"])
            if not option_elements:
                logger.error("No options found")
                return None

            options = []
            option_ids = []
            for opt in option_elements:
                # Get the option text from nested <p> tag
                p_elem = await opt.query_selector("p")
                if p_elem:
                    text = await p_elem.inner_text()
                    options.append(text.strip())

                # Get the option ID for later reference
                opt_id = await opt.get_attribute("data-qa-value")
                option_ids.append(opt_id)

            # Get question number as ID
            current, total = await self.get_progress()
            question_id = f"q{current}_of_{total}"

            logger.info(f"Extracted question {current}/{total}: {question_text[:50]}...")
            logger.debug(f"Options: {options}")

            return Question(
                id=question_id,
                text=question_text,
                options=options
            )

        except Exception as e:
            logger.error(f"Error extracting question: {e}")
            return None

    async def select_option(self, option_index: int) -> bool:
        """
        Select an option by its index (0-based).

        Returns True if successful.
        """
        try:
            option_elements = await self.page.query_selector_all(self.SELECTORS["options_container"])

            if option_index < 0 or option_index >= len(option_elements):
                logger.error(f"Invalid option index: {option_index} (have {len(option_elements)} options)")
                return False

            # Click the label/input within the option container
            option = option_elements[option_index]
            label = await option.query_selector("label")
            if label:
                await label.click()
                logger.info(f"Selected option {option_index}")
                return True
            else:
                # Fallback: click the option container itself
                await option.click()
                logger.info(f"Selected option {option_index} (fallback)")
                return True

        except Exception as e:
            logger.error(f"Error selecting option: {e}")
            return False

    async def click_next(self) -> bool:
        """Click the next question button to advance, or submit if on last question."""
        try:
            # Check if we're on the last question
            current, total = await self.get_progress()

            if current == total:
                # Last question - click submit instead
                logger.info("On last question, clicking submit")
                return await self.click_submit()

            next_btn = await self.page.query_selector(self.SELECTORS["next_button"])
            if not next_btn:
                logger.warning("Next button not found, trying submit button")
                return await self.click_submit()

            # Check if button is disabled (try submit if so)
            is_disabled = await next_btn.get_attribute("disabled")
            if is_disabled is not None:
                logger.info("Next button disabled, trying submit button")
                return await self.click_submit()

            await next_btn.click()
            logger.info("Clicked next question button")

            # Wait for page to update
            await self.page.wait_for_timeout(1000)

            return True

        except Exception as e:
            logger.error(f"Error clicking next: {e}")
            return False

    async def click_submit(self) -> bool:
        """Click the final submit button (for submitting all answers at end)."""
        try:
            submit_btn = await self.page.query_selector(self.SELECTORS["submit_button"])
            if not submit_btn:
                logger.error("Submit button not found")
                return False

            # Check if button is disabled
            is_disabled = await submit_btn.get_attribute("disabled")
            if is_disabled is not None:
                logger.warning("Submit button is disabled")
                return False

            await submit_btn.click()
            logger.info("Clicked submit button")

            # Wait for page to update
            await self.page.wait_for_timeout(1000)

            return True

        except Exception as e:
            logger.error(f"Error clicking submit: {e}")
            return False

    async def is_finished(self) -> bool:
        """Check if the quiz is complete."""
        try:
            current, total = await self.get_progress()

            # If we can't find progress info, check for quiz completion indicators
            if current == 0 and total == 0:
                # Look for completion page indicators
                # This may need adjustment based on actual Becker completion page
                question_elem = await self.page.query_selector(self.SELECTORS["question_text"])
                return question_elem is None

            # We're done if we've answered all questions
            # Note: This logic may need refinement based on actual behavior
            return False

        except Exception as e:
            logger.error(f"Error checking if finished: {e}")
            return False

    async def wait_for_next_question(self, timeout: int = 10000) -> bool:
        """Wait for the next question to load after submitting."""
        try:
            await self.page.wait_for_selector(
                self.SELECTORS["question_text"],
                timeout=timeout
            )
            return True
        except Exception as e:
            logger.warning(f"Timeout waiting for next question: {e}")
            return False
