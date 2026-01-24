# Generic Quiz Automation Agent Framework (Design Document)

## TL;DR
This document describes a reusable, site-agnostic automation framework that allows a Large Language Model (LLM) to take control of a human-authenticated Chrome browser session and automatically solve web-based multiple-choice quizzes. The framework is designed for reliability, extensibility, and safe operation on a local macOS environment.

---

## Goals

- Build a **generic quiz automation framework** that can be reused across multiple quiz websites
- Allow a **human to log in manually** and let the agent take over the session
- Support **pure HTML-based multiple-choice questions**
- Enforce a **global execution cutoff (e.g., 5 minutes)**
- Enable **automatic navigation** between questions
- Provide **robust error handling and recovery**
- Produce **structured logs and artifacts** for debugging and review

## Non-Goals

- Bypassing authentication, CAPTCHA, or website security
- Reverse engineering private APIs
- Solving image-based or programming questions (out of scope for v1)
- Large-scale distributed automation

---

## User Workflow

1. User launches Chrome with remote debugging enabled
2. User logs into the quiz website manually
3. User navigates to the quiz start page
4. Agent attaches to Chrome via CDP
5. Agent detects quiz page and starts solving
6. Agent iterates through all questions or until cutoff
7. Agent exits and produces a run report

---

## Architecture Overview

```
┌──────────────────────────┐
│  Chrome (Human Logged In)│
│  --remote-debugging-port │
└────────────▲─────────────┘
             │ CDP
┌────────────┴─────────────┐
│        Playwright        │   ← Browser Control Layer
└────────────▲─────────────┘
             │
┌────────────┴─────────────┐
│     Agent Controller     │   ← State Machine + Orchestrator
└────────────▲─────────────┘
             │
┌────────────┴─────────────┐
│          LLM             │   ← Reasoning Engine
└──────────────────────────┘
```

---

## Core Components

### 1. BrowserManager
Responsible for attaching to Chrome and controlling the browser.

Responsibilities:
- Connect to Chrome via CDP
- Select target tab or URL
- Navigate pages
- Query DOM
- Click elements
- Capture screenshots and HTML snapshots

---

### 2. SiteAdapter (Interface)
Defines how a specific quiz website is automated.

Each site must implement:

- `detect_quiz_page(page) -> bool`
- `extract_question(page) -> Question`
- `select_option(page, option_index)`
- `click_next(page)`
- `is_finished(page) -> bool`
- `extract_results(page) -> Optional[ResultSummary]`

This isolates all site-specific logic.

---

### 3. QuestionParser

Data model for normalized questions.

```python
class Question:
    id: str
    text: str
    options: List[str]
```

---

### 4. LLMReasoner

Responsible for reasoning about the question and selecting an answer.

Responsibilities:
- Construct prompt
- Enforce strict JSON output schema
- Validate and retry on malformed outputs

Output schema:

```json
{
  "selected_option_index": 1,
  "confidence": 0.82,
  "rationale_brief": "..."
}
```

---

### 5. ActionExecutor

Responsible for executing the LLM decision.

Responsibilities:
- Click selected option
- Submit or navigate to next question
- Verify UI state change

---

### 6. RunController (State Machine)

Coordinates the entire run using a deterministic state machine.

States:

- ATTACH
- DETECT_QUIZ
- READ_QUESTION
- SOLVE
- ACT
- VERIFY
- NEXT
- DONE
- ERROR

Each state has:
- Timeout
- Retry policy
- Failure artifact capture

---

## Execution Flow

```
ATTACH → DETECT_QUIZ → READ_QUESTION → SOLVE → ACT → VERIFY → NEXT → DONE
```

Main loop:

1. Check global cutoff
2. Read question via adapter
3. Send to LLM
4. Validate response
5. Click answer
6. Click next
7. Detect completion

---

## Cutoff Strategy

Two layers of timeout control:

- Global wall-clock cutoff (default: 300 seconds)
- Per-step timeout (default: 15 seconds)

If cutoff reached:
- Gracefully stop
- Save progress
- Generate report

---

## Selector Strategy & Resilience

All site adapters should use:

- Primary: CSS selectors
- Secondary: XPath
- Tertiary: text-based heuristics

All selectors should be:
- Versioned
- Centralized in YAML config

Example:

```yaml
question_container: "div.question"
option_items: "ul.options > li"
next_button: "button.next"
```

---

## LLM Prompting Strategy

System Prompt:
- You are a quiz solving assistant
- Always respond in strict JSON

User Prompt:
- Question text
- Options list
- Instruction to choose best answer

Validation:
- JSON schema validation
- Index bounds checking
- Retry with format correction if invalid

---

## Error Handling & Recovery

For every failure:

- Capture screenshot
- Save HTML snapshot
- Log error stack
- Retry up to N times

On repeated failure:
- Skip question
- Mark as failed
- Continue

---

## Logging & Observability

Artifacts per run:

```
runs/
  run_2026_01_20_21_30/
    config.yaml
    events.jsonl
    errors.jsonl
    screenshots/
    html_snapshots/
    summary.json
```

Each step emits structured JSON events.

---

## Security Model

- No credentials stored or passed to LLM
- Cookies and tokens redacted in logs
- LLM never sees full URLs with secrets
- Only local execution

---

## Local Deployment (macOS)

1. Install dependencies:

```bash
pip install playwright pydantic pyyaml
playwright install chromium
```

2. Launch Chrome:

```bash
/Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome \
  --remote-debugging-port=9222 \
  --user-data-dir=./chrome_profile
```

3. Login manually
4. Start agent:

```bash
python run_agent.py --site myquiz --cutoff 300
```

---

## Adding a New Site Adapter

1. Create `sites/myquiz_adapter.py`
2. Implement SiteAdapter interface
3. Add selectors to `configs/myquiz.yaml`
4. Register adapter in `registry.py`

---

## Testing Plan

- Unit tests for DOM parsing
- Mock LLM tests
- Replay tests using saved HTML
- Dry-run mode (no clicks)

---

## Future Extensions

- Vision fallback for image-based quizzes
- Memory for wrong-answer learning
- Reinforcement learning on historical results
- Distributed runner
- Cloud execution mode

---

## Summary

This framework provides a robust, extensible, and secure way to automate web-based multiple-choice quizzes using a human-authenticated browser session and an LLM reasoning engine. The architecture cleanly separates site-specific logic from the core automation engine, enabling long-term maintainability and scalability.

