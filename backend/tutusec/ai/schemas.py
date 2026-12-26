from typing import Literal

from pydantic import BaseModel, ConfigDict


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CodeSuggestion(Strict):
    language: str
    code: str
    note: str


class FindingAnalysis(Strict):
    finding_id: str
    plain_explanation: str
    technical_risk: str
    business_impact: str
    affected: list[str]
    remediation_steps: list[str]
    code_suggestion: CodeSuggestion | None
    verdict: Literal["likely_real", "possible_false_positive", "needs_manual_check"]
    uncertainty: str
    priority: Literal["fix_first", "fix_soon", "plan", "optional"]


class KeyRisk(Strict):
    text: str
    finding_ids: list[str]


class AssessmentSummary(Strict):
    overview: str
    key_risks: list[KeyRisk]
    fix_order: list[str]
    what_was_not_covered: str
