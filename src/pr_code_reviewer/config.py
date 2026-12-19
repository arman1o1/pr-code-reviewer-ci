"""Configuration and runtime settings for pr-code-reviewer-ci."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_DIR.parent.parent
DEFAULT_AGENTS_MD_PATH = PACKAGE_DIR / "agent" / "memories" / "AGENTS.md"


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_int(value: str | None, default: int) -> int:
    if value is None or not value.strip():
        return default
    try:
        return int(value.strip())
    except ValueError:
        return default


def _resolve_project_root() -> Path:
    """Resolve repository root when running from source, or cwd when installed."""
    if (PROJECT_ROOT / "fixtures").is_dir():
        return PROJECT_ROOT
    return Path.cwd()


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings loaded from environment variables."""

    project_root: Path
    reviewer_model: str = "openai:gpt-6.2-sol"
    grader_model: str = "openai:gpt-6.2-sol"
    analyst_model: str = "openai:gpt-6.3-astra"
    max_agent_turns: int = 14
    max_rubric_iterations: int = 3
    model_call_limit: int = 30
    agents_md_path: Path = DEFAULT_AGENTS_MD_PATH
    fixtures_dir: Path = PROJECT_ROOT / "fixtures"
    output_runs_dir: Path = PROJECT_ROOT / "data" / "runs"
    feedback_store_path: Path = PROJECT_ROOT / "data" / "feedback_store.json"
    github_token: str = ""
    github_repository: str = ""
    webhook_secret: str = ""
    webhook_port: int = 5055
    allow_unsigned_webhooks: bool = False

    @property
    def pr_diffs_dir(self) -> Path:
        return self.fixtures_dir / "pr_diffs"

    @property
    def feedback_dir(self) -> Path:
        return self.fixtures_dir / "historical_feedback"


def get_settings(
    *,
    env_file: Path | None = None,
    load_env: bool = True,
) -> Settings:
    """Build a Settings instance from the current environment without clobbering existing vars."""
    root = _resolve_project_root()
    if load_env:
        candidate_env = env_file if env_file is not None else root / ".env"
        if candidate_env.is_file():
            load_dotenv(candidate_env, override=False)

    fixtures_dir = Path(os.getenv("FIXTURES_DIR", str(root / "fixtures"))).resolve()
    output_runs_dir = Path(os.getenv("OUTPUT_RUNS_DIR", str(root / "data" / "runs"))).resolve()
    feedback_store_path = Path(
        os.getenv("FEEDBACK_STORE_PATH", str(root / "data" / "feedback_store.json"))
    ).resolve()
    agents_md_path = Path(os.getenv("AGENTS_MD_PATH", str(DEFAULT_AGENTS_MD_PATH))).resolve()

    return Settings(
        project_root=root,
        reviewer_model=os.getenv("REVIEWER_MODEL", "openai:gpt-6.2-sol"),
        grader_model=os.getenv("GRADER_MODEL", "openai:gpt-6.2-sol"),
        analyst_model=os.getenv("ANALYST_MODEL", "openai:gpt-6.3-astra"),
        max_agent_turns=_parse_int(os.getenv("MAX_AGENT_TURNS"), 14),
        max_rubric_iterations=_parse_int(os.getenv("MAX_RUBRIC_ITERATIONS"), 3),
        model_call_limit=_parse_int(os.getenv("MODEL_CALL_LIMIT"), 30),
        agents_md_path=agents_md_path,
        fixtures_dir=fixtures_dir,
        output_runs_dir=output_runs_dir,
        feedback_store_path=feedback_store_path,
        github_token=os.getenv("GITHUB_TOKEN", ""),
        github_repository=os.getenv("GITHUB_REPOSITORY", ""),
        webhook_secret=os.getenv("WEBHOOK_SECRET", ""),
        webhook_port=_parse_int(os.getenv("WEBHOOK_PORT"), 5055),
        allow_unsigned_webhooks=_parse_bool(os.getenv("ALLOW_UNSIGNED_WEBHOOKS"), default=False),
    )
