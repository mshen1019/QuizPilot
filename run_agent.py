#!/usr/bin/env python3
"""
Quiz Automation Agent - Main Entry Point

Usage:
    1. Launch Chrome with remote debugging:
       /Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome \
           --remote-debugging-port=9222 \
           --user-data-dir=./chrome_profile

    2. Log into the quiz website manually and navigate to the quiz

    3. Ensure .env file contains OPENAI_API_KEY or set it:
       export OPENAI_API_KEY="your-key-here"

    4. Run the agent:
       python run_agent.py --cutoff 300
"""

# Load environment variables from .env file
from dotenv import load_dotenv
load_dotenv()

import argparse
import asyncio
import json
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any

from browser_manager import BrowserManager
from becker_adapter import BeckerAdapter
from llm_reasoner import LLMReasoner
from models import Question, LLMAnswer

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S"
)
logger = logging.getLogger("agent")


class QuizAgent:
    """Main agent controller for quiz automation."""

    def __init__(
        self,
        cutoff_seconds: int = 300,
        cdp_url: str = "http://localhost:9222",
        model: str = "gpt-4o",
        dry_run: bool = False
    ):
        self.cutoff_seconds = cutoff_seconds
        self.dry_run = dry_run
        self.start_time = None

        self.browser = BrowserManager(cdp_url)
        self.reasoner = LLMReasoner(model=model)
        self.adapter = None  # Set after connection

        # Run tracking
        self.events: List[Dict[str, Any]] = []
        self.questions_answered = 0
        self.questions_skipped = 0
        self.questions_failed = 0

    def _log_event(self, event_type: str, data: Dict[str, Any] = None):
        """Log a structured event."""
        event = {
            "timestamp": datetime.now().isoformat(),
            "elapsed_seconds": time.time() - self.start_time if self.start_time else 0,
            "type": event_type,
            "data": data or {}
        }
        self.events.append(event)
        logger.debug(f"Event: {event_type} - {data}")

    def _check_cutoff(self) -> bool:
        """Check if we've exceeded the time cutoff."""
        if self.start_time is None:
            return False
        elapsed = time.time() - self.start_time
        return elapsed >= self.cutoff_seconds

    async def run(self) -> Dict[str, Any]:
        """Main execution loop."""
        self.start_time = time.time()
        self._log_event("run_started", {"cutoff_seconds": self.cutoff_seconds})

        try:
            # Connect to browser
            logger.info("Connecting to Chrome...")
            page = await self.browser.connect()
            self.adapter = BeckerAdapter(page)
            self._log_event("browser_connected", {"url": page.url})

            # Verify we're on a quiz page
            if not await self.adapter.detect_quiz_page():
                logger.error("Not on a quiz page. Please navigate to the quiz first.")
                self._log_event("error", {"message": "Not on quiz page"})
                return self._generate_report()

            logger.info("Quiz page detected. Starting automation...")
            self._log_event("quiz_detected")

            # Main loop
            while not self._check_cutoff():
                # Check if quiz is finished
                if await self.adapter.is_finished():
                    logger.info("Quiz completed!")
                    self._log_event("quiz_completed")
                    break

                # Get current progress
                current, total = await self.adapter.get_progress()
                logger.info(f"Processing question {current}/{total}")

                # Extract question
                question = await self.adapter.extract_question()
                if not question:
                    logger.error("Failed to extract question")
                    self._log_event("extraction_failed")
                    self.questions_failed += 1

                    # Try to move forward anyway
                    if not self.dry_run:
                        await self.adapter.click_next()
                    continue

                self._log_event("question_extracted", {
                    "question_id": question.id,
                    "text_preview": question.text[:100],
                    "num_options": len(question.options)
                })

                # Get LLM answer
                answer = await self.reasoner.solve(question)
                if not answer:
                    logger.error("LLM failed to provide answer")
                    self._log_event("llm_failed", {"question_id": question.id})
                    self.questions_skipped += 1
                    continue

                self._log_event("answer_selected", {
                    "question_id": question.id,
                    "selected_index": answer.selected_option_index,
                    "selected_text": question.options[answer.selected_option_index],
                    "confidence": answer.confidence,
                    "rationale": answer.rationale_brief
                })

                if self.dry_run:
                    logger.info(f"[DRY RUN] Would select: {question.options[answer.selected_option_index]}")
                    break  # Exit after first question in dry run

                # Select the answer
                if not await self.adapter.select_option(answer.selected_option_index):
                    logger.error("Failed to select option")
                    self._log_event("selection_failed")
                    self.questions_failed += 1
                    continue

                # Small delay to let UI update
                await asyncio.sleep(0.5)

                # Click next to advance
                if not await self.adapter.click_next():
                    logger.error("Failed to click next")
                    self._log_event("next_failed")
                    self.questions_failed += 1
                    continue

                self.questions_answered += 1
                self._log_event("answer_submitted", {"question_id": question.id})

                # Wait for next question to load
                await self.adapter.wait_for_next_question()

                # Brief pause between questions
                await asyncio.sleep(1)

            if self._check_cutoff():
                logger.warning(f"Time cutoff reached ({self.cutoff_seconds}s)")
                self._log_event("cutoff_reached")

        except Exception as e:
            logger.exception(f"Agent error: {e}")
            self._log_event("error", {"message": str(e)})

        finally:
            await self.browser.close()
            self._log_event("run_completed")

        return self._generate_report()

    def _generate_report(self) -> Dict[str, Any]:
        """Generate final run report."""
        elapsed = time.time() - self.start_time if self.start_time else 0

        report = {
            "summary": {
                "total_time_seconds": round(elapsed, 2),
                "questions_answered": self.questions_answered,
                "questions_skipped": self.questions_skipped,
                "questions_failed": self.questions_failed,
                "cutoff_reached": self._check_cutoff()
            },
            "events": self.events
        }

        return report


def save_report(report: Dict[str, Any], output_dir: Path):
    """Save run report to files."""
    output_dir.mkdir(parents=True, exist_ok=True)

    # Save summary
    summary_path = output_dir / "summary.json"
    with open(summary_path, "w") as f:
        json.dump(report["summary"], f, indent=2)
    logger.info(f"Summary saved to {summary_path}")

    # Save full events log
    events_path = output_dir / "events.jsonl"
    with open(events_path, "w") as f:
        for event in report["events"]:
            f.write(json.dumps(event) + "\n")
    logger.info(f"Events saved to {events_path}")


async def main():
    parser = argparse.ArgumentParser(description="Quiz Automation Agent")
    parser.add_argument(
        "--cutoff",
        type=int,
        default=300,
        help="Global time cutoff in seconds (default: 300)"
    )
    parser.add_argument(
        "--cdp-url",
        default="http://localhost:9222",
        help="Chrome DevTools Protocol URL (default: http://localhost:9222)"
    )
    parser.add_argument(
        "--model",
        default="gpt-4o",
        help="OpenAI model to use (default: gpt-4o)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Extract and solve one question without clicking"
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Directory to save run artifacts"
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable verbose logging"
    )

    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    # Create output directory with timestamp
    if args.output_dir is None:
        timestamp = datetime.now().strftime("%Y_%m_%d_%H_%M")
        args.output_dir = Path("runs") / f"run_{timestamp}"

    logger.info("=" * 50)
    logger.info("Quiz Automation Agent")
    logger.info("=" * 50)
    logger.info(f"Cutoff: {args.cutoff}s")
    logger.info(f"Model: {args.model}")
    logger.info(f"Dry run: {args.dry_run}")
    logger.info("=" * 50)

    agent = QuizAgent(
        cutoff_seconds=args.cutoff,
        cdp_url=args.cdp_url,
        model=args.model,
        dry_run=args.dry_run
    )

    report = await agent.run()

    # Print summary
    print("\n" + "=" * 50)
    print("RUN SUMMARY")
    print("=" * 50)
    for key, value in report["summary"].items():
        print(f"  {key}: {value}")
    print("=" * 50)

    # Save artifacts
    save_report(report, args.output_dir)


if __name__ == "__main__":
    asyncio.run(main())
