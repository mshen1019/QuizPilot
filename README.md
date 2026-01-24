# Quiz Automation Agent

A framework for automating web-based multiple-choice quizzes using an LLM reasoning engine.

## Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
playwright install chromium
```

### 2. Set OpenAI API Key

```bash
export OPENAI_API_KEY="your-api-key-here"
```

### 3. Launch Chrome with Remote Debugging

```bash
/Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome \
    --remote-debugging-port=9222 \
    --user-data-dir=./chrome_profile
```

### 4. Log In Manually

1. In the Chrome window that opens, navigate to your quiz website
2. Log in with your credentials
3. Navigate to the quiz/exam page

### 5. Run the Agent

```bash
# Dry run (test extraction without clicking)
python run_agent.py --dry-run

# Full run with 5-minute cutoff
python run_agent.py --cutoff 300

# Verbose mode
python run_agent.py --cutoff 300 -v
```

## Command Line Options

| Option | Default | Description |
|--------|---------|-------------|
| `--cutoff` | 300 | Global time limit in seconds |
| `--cdp-url` | http://localhost:9222 | Chrome DevTools Protocol URL |
| `--model` | gpt-4o | OpenAI model to use |
| `--dry-run` | false | Test without clicking |
| `--output-dir` | runs/run_TIMESTAMP | Output directory for artifacts |
| `-v, --verbose` | false | Enable debug logging |

## Output

Each run creates artifacts in the output directory:

```
runs/run_2026_01_20_21_30/
    summary.json      # Run statistics
    events.jsonl      # Detailed event log
```

## Project Structure

```
GPT_autoscript/
├── run_agent.py        # Main entry point
├── browser_manager.py  # Chrome CDP connection
├── becker_adapter.py   # Site-specific logic
├── llm_reasoner.py     # OpenAI integration
├── models.py           # Data models
├── requirements.txt    # Dependencies
└── README.md           # This file
```

## Adding New Sites

1. Create a new adapter in `{site}_adapter.py`
2. Implement these methods:
   - `detect_quiz_page()` - Check if on quiz page
   - `extract_question()` - Get question and options
   - `select_option(index)` - Click an answer
   - `click_submit()` - Submit/next button
   - `is_finished()` - Check completion

## Troubleshooting

**"No browser contexts found"**
- Make sure Chrome is running with `--remote-debugging-port=9222`

**"Not on a quiz page"**
- Navigate to the quiz in Chrome before running the agent

**"OPENAI_API_KEY not set"**
- Export your API key: `export OPENAI_API_KEY="sk-..."`
