"""Typed, auditable contracts for NeuroRoute.

Every run contains the decision evidence, selected route, component metrics,
confidence check, and any escalation. The frontend never has to infer why a
model or tool was selected.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


class InputType(str, Enum):
    text = "text"
    document = "document"
    image = "image"


class ComplexityTier(str, Enum):
    fast = "fast"
    standard = "standard"
    complex = "complex"


class RunRequest(BaseModel):
    prompt: str = Field(min_length=3, max_length=500)
    input_type: InputType = InputType.text


class VisionRequest(BaseModel):
    """Browser image upload encoded as a data URL; bytes are never persisted."""

    prompt: str = Field(default="Inspect this image for relevant visual details and safety concerns.", min_length=3, max_length=500)
    image_data_url: str = Field(min_length=32, max_length=12_000_000)


class VisionResult(BaseModel):
    actual_api_analysis: bool
    provider: Literal["openai", "local_diagnostics", "unavailable"]
    model: str
    summary: str
    notice: str
    reference_label: str | None = None
    reference_confidence: float | None = None
    reference_catalog_size: int = 0


class PresetRequest(BaseModel):
    preset: Literal["quick_math", "policy_question", "image_inspection", "high_risk"]


class ComplexityReport(BaseModel):
    score: float = Field(ge=0, le=1)
    tier: ComplexityTier
    risk: Literal["low", "medium", "high"]
    needs_retrieval: bool
    needs_tool: bool
    needs_vision: bool
    signals: list[str]
    decision: str


class GraphNode(BaseModel):
    id: str
    label: str
    kind: Literal["input", "router", "model", "retrieval", "tool", "check", "escalation", "output"]
    active: bool = True


class GraphEdge(BaseModel):
    source: str
    target: str
    label: str = ""


class RoutingGraph(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]


class ComponentRun(BaseModel):
    id: str
    label: str
    category: Literal["model", "retrieval", "tool", "verification", "vision"]
    role: str
    status: Literal["selected", "executed", "escalated"]
    latency_ms: int = Field(ge=0)
    cost_usd: float = Field(ge=0)
    confidence: float = Field(ge=0, le=1)
    output: str


class RouteResult(BaseModel):
    run_id: int
    timestamp: str
    prompt: str
    input_type: InputType
    complexity: ComplexityReport
    graph: RoutingGraph
    components: list[ComponentRun]
    final_answer: str
    confidence_before_check: float = Field(ge=0, le=1)
    confidence: float = Field(ge=0, le=1)
    threshold: float = Field(ge=0, le=1)
    escalated: bool
    escalation_reason: str | None = None
    latency_ms: int = Field(ge=0)
    cost_usd: float = Field(ge=0)
    baseline_latency_ms: int = Field(ge=0)
    baseline_cost_usd: float = Field(ge=0)
    saved_latency_pct: float
    saved_cost_pct: float
    trace: list[dict[str, str]]
    history: list[dict[str, Any]] = []


class VisionUploadResponse(BaseModel):
    route: RouteResult
    vision: VisionResult


class EvaluationRow(BaseModel):
    category: str
    tasks: int
    adaptive_latency_ms: int
    fixed_latency_ms: int
    adaptive_cost_usd: float
    fixed_cost_usd: float
    adaptive_quality: float
    fixed_quality: float


class EvaluationReport(BaseModel):
    task_count: int
    adaptive_latency_ms: int
    fixed_latency_ms: int
    adaptive_cost_usd: float
    fixed_cost_usd: float
    adaptive_quality: float
    fixed_quality: float
    latency_saved_pct: float
    cost_saved_pct: float
    escalation_coverage_pct: float
    rows: list[EvaluationRow]
    methodology: str
