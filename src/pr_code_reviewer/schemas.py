"""Pydantic data models and schemas for pr-code-reviewer-ci across all four loops."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

IssueType = Literal["logic_error", "security_flaw", "edge_case", "performance_bottleneck"]
ReviewStatus = Literal["CHANGES_REQUESTED", "COMMENTED", "APPROVED"]


class DiffHunk(BaseModel):
    """A single change hunk within a unified diff."""

    old_start: int
    old_lines: int
    new_start: int
    new_lines: int
    lines: list[str] = Field(default_factory=list)


class ParsedDiff(BaseModel):
    """Parsed representation of a file's diff."""

    file_path: str
    is_new_file: bool = False
    is_deleted_file: bool = False
    hunks: list[DiffHunk] = Field(default_factory=list)
    added_lines: int = 0
    deleted_lines: int = 0


class PullRequestPayload(BaseModel):
    """Normalized Pull Request representation for review."""

    pr_id: str
    title: str
    author: str
    base_branch: str = "main"
    head_branch: str
    raw_diff: str
    parsed_diffs: list[ParsedDiff] = Field(default_factory=list)


class ReviewComment(BaseModel):
    """A single actionable inline review comment generated in Loop 1."""

    comment_id: str
    file_path: str
    line_number: int
    quote: str = Field(
        description="Exact verbatim line or lines from the diff being commented on",
    )
    issue_type: IssueType
    description: str = Field(description="Clear explanation of the defect")
    failure_impact: str = Field(
        description="Specific production failure scenario this bug will cause",
    )
    replacement_code: str = Field(description="Concrete, drop-in replacement code snippet")


class ReviewReport(BaseModel):
    """Complete PR review deliverable written to /review_report.json."""

    pr_id: str
    title: str
    status: ReviewStatus
    summary: str
    comments: list[ReviewComment] = Field(default_factory=list)
    analyzed_files: list[str] = Field(default_factory=list)


class CriterionVerdict(BaseModel):
    """Grader result for an individual rubric criterion in Loop 2."""

    criterion: str
    passed: bool
    quote: str | None = Field(
        default="",
        description="Verbatim quote from deliverable satisfying criterion",
    )
    gap: str | None = Field(
        default="",
        description="Required remediation if criterion failed",
    )


class GraderResponse(BaseModel):
    """Loop 2 Grader output evaluating review quality against rubric."""

    result: Literal["satisfied", "needs_revision", "failed"]
    verdicts: list[CriterionVerdict] = Field(default_factory=list)
    overall_feedback: str = ""


class DeveloperFeedback(BaseModel):
    """Captured developer reaction to an individual posted review comment."""

    pr_id: str
    comment_id: str
    reaction: Literal["thumbs_up", "thumbs_down", "neutral"]
    resolution: Literal["accepted", "dismissed", "ignored"]
    developer_note: str | None = ""
    comment_snapshot: ReviewComment | None = None


class HarnessChange(BaseModel):
    """Loop 4 surgical instruction proposal optimizing AGENTS.md."""

    target: Literal["prompt", "rubric", "tool"] = "prompt"
    issue: str = Field(
        description="High-level systemic defect identified across historical runs",
    )
    recurrence: str = Field(
        description="Number of runs and IDs of runs showing this issue",
    )
    evidence: list[str] = Field(
        description="Verbatim excerpts of developer rejections or grader feedback",
    )
    section: str = Field(
        description="Exact markdown heading in AGENTS.md where change belongs",
    )
    change: str = Field(description="Literal text to append or insert")
    rejected: list[str] = Field(
        default_factory=list,
        description="Observations considered but rejected as noise",
    )
