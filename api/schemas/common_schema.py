"""Shared request/response envelope contracts; feature-specific result shapes do not belong here."""

from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, model_validator

from api.schemas.project_schema import ConfigOverridesSchema, ProjectRefSchema, ProjectSchema

ResultT = TypeVar("ResultT")
REQUEST_ID_PATTERN = r"^[A-Za-z0-9._:\-]+$"


class UsageItem(BaseModel):
    """One provider call made while serving the request."""

    provider: str
    operation: str
    model: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    image_count: int = 0
    latency_ms: int = 0
    est_cost_usd: float = 0.0
    status: Literal["ok", "error", "cached"] = "ok"


class ModuleErrorSchema(BaseModel):
    """A failure attributed to one module."""

    module: str
    code: str
    message: str
    retryable: bool = False


class ErrorResponse(BaseModel):
    """Body returned for non-module failures (auth, not found, provider down)."""

    status: Literal["failed"] = "failed"
    errors: list[ModuleErrorSchema]


class ImageRefSchema(BaseModel):
    """A backend-issued presigned GET URL."""

    model_config = ConfigDict(extra="forbid")

    url: str = Field(min_length=8, max_length=4096)
    kind: Literal["space_photo", "floor_plan", "other"] = "space_photo"
    image_id: str | None = Field(default=None, max_length=128)


class ModuleRequest(BaseModel):
    """Fields common to every module request."""

    model_config = ConfigDict(extra="forbid")

    request_id: str = Field(min_length=1, max_length=128, pattern=REQUEST_ID_PATTERN)
    run_type: Literal["landlord", "tenant"]
    project: ProjectSchema | None = None
    project_ref: ProjectRefSchema | None = None
    images: list[ImageRefSchema] = Field(default=[], max_length=20)
    config_overrides: ConfigOverridesSchema | None = None

    @model_validator(mode="after")
    def _one_project_source(self) -> "ModuleRequest":
        if self.project is not None and self.project_ref is not None:
            raise ValueError("send either project or project_ref, not both")
        return self


class AsyncModuleRequest(ModuleRequest):
    """Fields common to asynchronous requests; the result is also kept for GET /v1/jobs/{job_id}."""

    callback_url: str | None = Field(
        default=None,
        min_length=8,
        max_length=2048,
        description="Signed result callback. Omit to skip the callback and poll the job instead",
    )
    output_upload_urls: list[str] = Field(default=[], max_length=20)


class ModuleResponse(BaseModel, Generic[ResultT]):
    """Envelope for sync responses and async callbacks."""

    request_id: str
    status: Literal["completed", "partial", "failed"]
    results: ResultT | None = None
    errors: list[ModuleErrorSchema] = []
    usage: list[UsageItem] = []
    total_tokens: int = Field(
        default=0, ge=0, description="Input + output tokens across usage[]; basis for credits"
    )
    config_version: str
    prompt_version: str


class JobAcceptedResponse(BaseModel):
    """202 body for async endpoints; the result arrives by callback."""

    request_id: str
    job_id: str
    status: Literal["accepted"] = "accepted"
    usage: list[UsageItem] = []
    total_tokens: int = Field(default=0, ge=0, description="Always 0; tokens arrive by callback")
    config_version: str
    prompt_version: str
