from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Severity = Literal["critical", "high", "medium", "low", "informational"]
FindingStatus = Literal["open", "in_progress", "fixed", "accepted_risk", "false_positive"]
Category = Literal["security", "source", "dependencies", "configuration", "api", "functional", "accessibility"]


class In(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class SessionIn(In):
    access_token: str = Field(min_length=1, max_length=200)


class SessionOut(Out):
    token: str
    expires_at: int


class ApplicationIn(In):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field("", max_length=2000)


class TargetIn(In):
    url: str = Field(min_length=8, max_length=500)
    authorised: bool

    @field_validator("authorised")
    @classmethod
    def _must_confirm(cls, v):
        if not v:
            raise ValueError("Confirm that you own this site or have permission to test it")
        return v


class ActiveIn(In):
    allowed: bool


class LoginConfig(In):
    path: str = Field("/", max_length=300, pattern=r"^/([^/].*)?$")
    username: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=200)
    user_selector: str = Field(min_length=1, max_length=200)
    password_selector: str = Field(min_length=1, max_length=200)
    submit_selector: str = Field(min_length=1, max_length=200)
    success_text: str = Field(min_length=1, max_length=200)


class AssessmentConfig(In):
    test_against: Literal["upload", "target"] = "upload"
    active_scan: bool = False
    interactive: bool = False
    api_writes: bool = False
    api_spec: str | None = Field(None, max_length=500)
    max_pages: int = Field(6, ge=1, le=25)


class AssessmentIn(In):
    application_id: str
    artifact_id: str | None = None
    categories: list[Category] = Field(min_length=1, max_length=7)
    config: AssessmentConfig = AssessmentConfig()
    login: LoginConfig | None = None
    api_auth_header: str | None = Field(None, max_length=4000, pattern=r"^[\x20-\x7e]+$")


class RetestIn(In):
    artifact_id: str | None = None


class FindingPatch(In):
    status: FindingStatus
    note: str = Field("", max_length=1000)


class EnabledIn(In):
    enabled: bool


class ConfirmIn(In):
    confirm: Literal["DELETE"]


class ArtifactOut(Out):
    id: str
    filename: str
    sha256: str
    size: int
    kind: str
    detection: dict
    created_at: datetime


class TargetOut(Out):
    url: str
    verified: bool
    verified_at: datetime | None
    verified_by: str | None
    active_allowed: bool
    token: str
    file_url: str


class RunOut(Out):
    id: str
    engine: str
    engine_name: str
    purpose: str
    categories: list[str]
    status: str
    reason: str | None
    version: str | None
    step: str | None
    stats: dict
    started_at: datetime | None
    finished_at: datetime | None


class AssessmentOut(Out):
    id: str
    application_id: str
    application_name: str
    artifact: ArtifactOut | None
    status: str
    categories: list[str]
    config: dict
    retest_finding_id: str | None
    error: str | None
    cancel_requested: bool
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    counts: dict[str, int]
    resolved: int
    qa: dict[str, int]
    ai_summary: dict | None = None
    runs: list[RunOut] = []


class ApplicationOut(Out):
    id: str
    name: str
    description: str
    created_at: datetime
    technologies: list[str]
    type: str | None
    open_counts: dict[str, int]
    assessments: int
    last_assessment: AssessmentOut | None
    target: TargetOut | None
    artifacts: list[ArtifactOut] = []


class FindingOut(Out):
    id: str
    application_id: str
    application_name: str
    engine: str
    engine_name: str
    rule_id: str
    category: str
    title: str
    severity: str
    confidence: str
    classification: str
    component: str | None
    location: str | None
    line: int | None
    status: str
    detected_at: datetime
    last_checked_at: datetime | None
    last_check: str | None
    resolved_at: datetime | None


class EventOut(Out):
    at: datetime
    kind: str
    detail: str


class FindingDetail(FindingOut):
    description: str
    evidence: str
    impact: str
    business_impact: str
    remediation: str
    references: list[str]
    ai_analysis: dict | None
    events: list[EventOut]
    assessments: list[dict]


class FindingPage(Out):
    items: list[FindingOut]
    total: int


class QAOut(Out):
    id: str
    assessment_id: str
    application_id: str
    application_name: str
    engine: str
    category: str
    name: str
    status: str
    severity: str | None
    detail: str
    remediation: str
    url: str | None
    help_url: str | None
    has_screenshot: bool
    created_at: datetime
