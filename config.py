"""Configuration and constants for pr-code-reviewer-ci."""

import os
from pathlib import Path
from dotenv import load_dotenv

# Load workspace .env
PROJECT_ROOT = Path(__file__).resolve().parent
WORKSPACE_ROOT = PROJECT_ROOT.parent.parent
load_dotenv(WORKSPACE_ROOT / ".env", override=True)
load_dotenv(PROJECT_ROOT / ".env", override=True)

# LLM Models
DEFAULT_MODEL = os.getenv("REVIEWER_MODEL", "openai:gpt-5.4-mini")
GRADER_MODEL = os.getenv("GRADER_MODEL", "openai:gpt-5.4-mini")
ANALYST_MODEL = os.getenv("ANALYST_MODEL", "openai:gpt-5.5")

# Execution Bounds (Loop 1 & Loop 2 guardrails)
MAX_AGENT_TURNS = 14
MAX_RUBRIC_ITERATIONS = 3
MODEL_CALL_LIMIT = 30

# File Paths
MEMORIES_DIR = PROJECT_ROOT / "agent" / "memories"
AGENTS_MD_PATH = MEMORIES_DIR / "AGENTS.md"
FIXTURES_DIR = PROJECT_ROOT / "fixtures"
PR_DIFFS_DIR = FIXTURES_DIR / "pr_diffs"
FEEDBACK_DIR = FIXTURES_DIR / "historical_feedback"
OUTPUT_RUNS_DIR = PROJECT_ROOT / "data" / "runs"
FEEDBACK_STORE_PATH = PROJECT_ROOT / "data" / "feedback_store.json"

# GitHub App / Live Configuration
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")
GITHUB_REPOSITORY = os.getenv("GITHUB_REPOSITORY", "")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "local-dev-secret")
WEBHOOK_PORT = int(os.getenv("WEBHOOK_PORT", "5055"))
