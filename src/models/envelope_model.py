"""Module outcome envelope shared by endpoints and callbacks; HTTP contracts do not belong here."""

from typing import Any, Literal

from pydantic import BaseModel

from src.core.usage_collector import UsageRecord

OutcomeStatus = Literal["completed", "partial", "failed"]


class ModuleErrorInfo(BaseModel):
    """A failure attributed to one module."""

    module: str
    code: str
    message: str
    retryable: bool = False


class ModuleOutcome(BaseModel):
    """What one request produced, ready to return or send by callback."""

    request_id: str
    status: OutcomeStatus
    results: Any = None
    errors: list[ModuleErrorInfo] = []
    usage: list[UsageRecord] = []
    config_version: str
    prompt_version: str
