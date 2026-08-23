from __future__ import annotations

from typing import Any, List, Optional

from pydantic import BaseModel, Field


class Settings(BaseModel):
    active_profile: str = "openrouter"
    profiles: List[dict] = Field(default_factory=list)
    autopilot: bool = False


class ProviderProfile(BaseModel):
    id: str
    label: str
    kind: str
    base_url: str
    model: str
    api_key: str = ""
    max_tokens: int = 16000
    temperature: float = 0.3
    architect_model: Optional[str] = None
    builder_model: Optional[str] = None


class BusinessIdea(BaseModel):
    projectName: str
    oneLiner: str = ""
    problem: str = ""
    targetUsers: str = ""
    coreFeatures: List[str] = Field(default_factory=list)
    businessModel: str = ""
    monetization: str = ""
    integrations: List[str] = Field(default_factory=list)
    constraints: List[str] = Field(default_factory=list)
    compliance: List[str] = Field(default_factory=list)
    platform: str = "Web App"
    techPreferences: str = ""
    teamSkill: str = "Beginner"
    timeline: str = "1-3 months"
    successCriteria: str = ""


class CoreModule(BaseModel):
    id: str
    name: str
    purpose: str
    responsibilities: List[str] = Field(default_factory=list)
    files: List[str] = Field(default_factory=list)
    acceptance: List[str] = Field(default_factory=list)
    dependsOn: List[str] = Field(default_factory=list)


class Milestone(BaseModel):
    id: str
    name: str
    objective: str
    tasks: List[str] = Field(default_factory=list)
    filesToCreate: List[str] = Field(default_factory=list)
    definitionsOfDone: List[str] = Field(default_factory=list)


class Blueprint(BaseModel):
    projectName: str
    summary: str = ""
    techStack: dict = Field(default_factory=dict)
    systemArchitecture: str = ""
    dataFlow: str = ""
    directoryStructure: str = ""
    databaseSchema: str = ""
    apiDesign: str = ""
    authDesign: str = ""
    securityConsiderations: str = ""
    deploymentArchitecture: str = ""
    coreModules: List[CoreModule] = Field(default_factory=list)
    milestones: List[Milestone] = Field(default_factory=list)
    buildOrder: List[str] = Field(default_factory=list)
    risksAndAssumptions: List[str] = Field(default_factory=list)
    completeness: int = 0
    generatedBy: str = ""
    raw: str = ""


class Project(BaseModel):
    slug: str
    name: str
    createdAt: str
    updatedAt: str
    workspacePath: str = ""
    status: str = "idea"
    provider: str = "openrouter"
    businessIdea: BusinessIdea = Field(default_factory=BusinessIdea)
    blueprint: Optional[Blueprint] = None
    pipeline: dict = Field(default_factory=dict)
    attempt: int = 0


class PipelineEvent(BaseModel):
    type: str
    stage: str = ""
    status: str = ""
    message: str = ""
    detail: Any = None


class ActivityEvent(BaseModel):
    """Fine-grained agent activity streamed to the AI Activity panel:
    kind ∈ step | file | cmd | cmd_out | token | ai | plan | reasoning |
    ask | user | reply_ack | approval_request | approval_ack."""
    type: str = "activity"
    stage: str = ""
    kind: str = "step"
    message: str = ""
    detail: Any = None


class CommandResult(BaseModel):
    ok: bool
    stdout: str = ""
    stderr: str = ""
    code: int | None = None


# ---------- request bodies (route-boundary validation -> automatic 422s) ----------

class CreateProjectPayload(BaseModel):
    name: Optional[str] = None
    businessIdea: Optional[dict] = None


class UpdateIdeaPayload(BusinessIdea):
    pass


class SettingsPayload(BaseModel):
    profiles: Optional[List[dict]] = None
    active_profile: Optional[str] = None
    autopilot: Optional[bool] = None


class BuildPayload(BaseModel):
    profile_id: Optional[str] = None
    ask_timeout: Optional[float] = None


class ArchitectPayload(BaseModel):
    background: bool = False


class FileWritePayload(BaseModel):
    path: str
    content: str = ""


class EntryPayload(BaseModel):
    path: str
    type: str = "file"


class RunCommandPayload(BaseModel):
    command: str = ""
