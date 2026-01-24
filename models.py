from pydantic import BaseModel
from typing import List, Optional


class Question(BaseModel):
    """Normalized question data model."""
    id: str
    text: str
    options: List[str]


class LLMAnswer(BaseModel):
    """LLM response schema for quiz answers."""
    selected_option_index: int
    confidence: float
    rationale_brief: str


class QuizProgress(BaseModel):
    """Track quiz progress."""
    total_questions: int
    current_question: int
    answered: int
    skipped: int
    failed: int
