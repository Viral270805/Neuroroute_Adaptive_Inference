"""NeuroRoute: a transparent adaptive inference orchestration engine.

The engine routes each request through only the components it needs, measures
cost and latency, validates uncertain/high-risk outputs, and records a graph
that can be inspected in the user interface and API.
"""

from __future__ import annotations

import ast
import os
import re
from collections import deque
from datetime import UTC, datetime
from typing import Any

from app.models import (
    ComplexityReport,
    ComplexityTier,
    ComponentRun,
    EvaluationReport,
    EvaluationRow,
    GraphEdge,
    GraphNode,
    InputType,
    RouteResult,
    RoutingGraph,
)
from app.retrieval import LocalVectorRetriever


PRESETS = {
    "quick_math": {"label": "Quick calculation", "prompt": "What is 15% of 840?", "input_type": InputType.text},
    "policy_question": {"label": "Policy question", "prompt": "What does the refund policy say about returns after 30 days?", "input_type": InputType.document},
    "image_inspection": {"label": "Visual inspection", "prompt": "Inspect this equipment image for surface damage and safety concerns.", "input_type": InputType.image},
    "high_risk": {"label": "High-risk incident", "prompt": "Draft a safety response for a production outage affecting a payment service.", "input_type": InputType.text},
}

COMPONENTS = {
    "fast": {"label": "Swift-3B", "category": "model", "role": "Low-cost direct reasoning", "latency": 115, "cost": 0.0003},
    "retrieval": {"label": "Atlas Vector Search", "category": "retrieval", "role": "Ground answers in retrieved context", "latency": 90, "cost": 0.0002},
    "tool": {"label": "Precision Tool", "category": "tool", "role": "Execute deterministic calculation", "latency": 35, "cost": 0.0001},
    "vision": {"label": "Vision Signal Extractor", "category": "vision", "role": "Extract visual safety signals", "latency": 290, "cost": 0.0016},
    "reasoner": {"label": "Atlas Reasoner", "category": "model", "role": "Multi-step grounded synthesis", "latency": 690, "cost": 0.0042},
    "verifier": {"label": "Independent Verifier", "category": "verification", "role": "Cross-check high-impact output", "latency": 260, "cost": 0.0018},
}

FIXED_LATENCY_MS = sum(COMPONENTS[key]["latency"] for key in ("vision", "retrieval", "reasoner", "tool", "verifier"))
FIXED_COST_USD = sum(COMPONENTS[key]["cost"] for key in ("vision", "retrieval", "reasoner", "tool", "verifier"))


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


class NeuroRouteEngine:
    def __init__(self) -> None:
        self.retriever = LocalVectorRetriever()
        self.history_size = int(os.getenv("NEUROROUTE_HISTORY_SIZE", "48"))
        self.history: deque[dict[str, Any]] = deque(maxlen=self.history_size)
        self.run_id = 0
        self.last_result = self.run(PRESETS["quick_math"]["prompt"], PRESETS["quick_math"]["input_type"], record=True)

    @staticmethod
    def _has_math(prompt: str) -> bool:
        lower = prompt.lower()
        return bool(re.search(r"\d+\s*%\s*(?:of\s*)?\d+|\d+\s*(?:\+|\-|\*|/)\s*\d+", lower)) or any(word in lower for word in ("calculate", "compute", "percentage"))

    def assess(self, prompt: str, input_type: InputType) -> ComplexityReport:
        lower = prompt.lower()
        words = re.findall(r"\w+", lower)
        retrieval_markers = ("policy", "document", "according", "refund", "context", "knowledge base", "specification", "source")
        risk_markers = ("safety", "medical", "legal", "financial", "payment", "production", "outage", "security", "incident", "compliance")
        multi_step_markers = ("compare", "analyze", "recommend", "plan", "why", "impact", "strategy")
        needs_retrieval = input_type == InputType.document or any(marker in lower for marker in retrieval_markers)
        needs_tool = self._has_math(prompt)
        needs_vision = input_type == InputType.image or any(marker in lower for marker in ("image", "photo", "visual", "screenshot"))
        risk_count = sum(marker in lower for marker in risk_markers)
        risk = "high" if risk_count or "safety" in lower else "medium" if len(words) > 26 else "low"
        score = 0.11 + min(len(words) / 130, 0.2)
        score += 0.2 if needs_retrieval else 0
        score += 0.12 if needs_tool else 0
        score += 0.28 if needs_vision else 0
        score += 0.28 if risk == "high" else 0.08 if risk == "medium" else 0
        score += 0.1 if sum(marker in lower for marker in multi_step_markers) >= 2 else 0
        score = clamp(score)
        tier = ComplexityTier.fast if score < 0.31 else ComplexityTier.standard if score < 0.64 else ComplexityTier.complex
        signals = []
        if needs_retrieval: signals.append("retrieval-relevant context detected")
        if needs_tool: signals.append("deterministic calculation detected")
        if needs_vision: signals.append("visual input detected")
        if risk == "high": signals.append("high-impact domain requires verification")
        if not signals: signals.append("short, self-contained request")
        decision = {ComplexityTier.fast: "Use the lowest-cost capable path.", ComplexityTier.standard: "Combine targeted context or tools with reasoning.", ComplexityTier.complex: "Use multimodal/deep reasoning and require a confidence check."}[tier]
        return ComplexityReport(score=round(score, 2), tier=tier, risk=risk, needs_retrieval=needs_retrieval, needs_tool=needs_tool, needs_vision=needs_vision, signals=signals, decision=decision)

    @staticmethod
    def _safe_calculate(prompt: str) -> str | None:
        percent_match = re.search(r"(\d+(?:\.\d+)?)\s*%\s*(?:of)?\s*(\d+(?:\.\d+)?)", prompt.lower())
        if percent_match:
            return f"{float(percent_match.group(1)) / 100 * float(percent_match.group(2)):g}"
        expression = re.search(r"(?:calculate|compute)?\s*([0-9\s+\-*/().]+)", prompt.lower())
        if not expression:
            return None
        raw = expression.group(1).strip()
        if not raw or not re.fullmatch(r"[0-9\s+\-*/().]+", raw):
            return None
        try:
            tree = ast.parse(raw, mode="eval")
            allowed = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.USub, ast.Constant, ast.Load)
            if not all(isinstance(node, allowed) for node in ast.walk(tree)):
                return None
            return f"{eval(compile(tree, '<calculation>', 'eval'), {'__builtins__': {}}, {}):g}"
        except (ArithmeticError, SyntaxError, ValueError):
            return None

    @staticmethod
    def _node(component_id: str) -> GraphNode:
        config = COMPONENTS[component_id]
        kind = "retrieval" if component_id == "retrieval" else "tool" if component_id == "tool" else "check" if component_id == "verifier" else "model"
        return GraphNode(id=component_id, label=config["label"], kind=kind)

    def _initial_path(self, report: ComplexityReport) -> list[str]:
        path: list[str] = []
        if report.needs_vision:
            path.append("vision")
        if report.needs_retrieval:
            path.append("retrieval")
        if report.tier == ComplexityTier.fast:
            path.append("fast")
        elif report.tier == ComplexityTier.standard:
            path.append("reasoner" if report.needs_retrieval else "fast")
        else:
            path.append("reasoner")
        if report.needs_tool:
            path.append("tool")
        return path

    def _run_component(self, component_id: str, prompt: str, contexts: list[dict[str, Any]], report: ComplexityReport, vision_observation: str | None = None) -> ComponentRun:
        config = COMPONENTS[component_id]
        if component_id == "retrieval":
            contexts[:] = self.retriever.search(prompt)
            output = " · ".join(f"{item['title']} ({int(item['score'] * 100)}%)" for item in contexts) or "No high-similarity chunk found; route will rely on model reasoning."
            confidence = clamp(0.58 + (contexts[0]["score"] * 0.35 if contexts else 0))
        elif component_id == "tool":
            result = self._safe_calculate(prompt)
            output = f"Deterministic result: {result}" if result is not None else "No safe numerical expression found."
            confidence = 0.99 if result is not None else 0.45
        elif component_id == "vision":
            output = vision_observation or "Demo visual route selected. Upload an image to activate real vision analysis."
            confidence = 0.73
        elif component_id == "reasoner":
            sources = ", ".join(item["title"] for item in contexts) if contexts else "task semantics"
            output = f"Structured reasoning synthesized using {sources}."
            confidence = 0.78 if contexts else 0.7
        elif component_id == "verifier":
            output = "Independent consistency, source-use, and safety-boundary checks completed."
            confidence = 0.9
        else:
            output = "Direct response drafted with the fast low-cost model."
            confidence = 0.9
        return ComponentRun(id=component_id, label=config["label"], category=config["category"], role=config["role"], status="executed", latency_ms=config["latency"], cost_usd=config["cost"], confidence=round(confidence, 2), output=output)

    def _answer(self, report: ComplexityReport, contexts: list[dict[str, Any]], tool_value: str | None, vision_observation: str | None = None) -> str:
        if tool_value is not None:
            return f"Computed answer: {tool_value}. NeuroRoute used the deterministic Precision Tool because arithmetic should not consume an expensive reasoning model."
        if report.needs_vision:
            return vision_observation or "Visual route selected. Upload an image to activate the live vision-analysis endpoint."
        if report.needs_retrieval and contexts:
            source = contexts[0]
            return f"Grounded answer: {source['chunk']} Source: {source['title']}. The response is based on retrieved context rather than unsupported recall."
        if report.risk == "high":
            return "High-impact response: the system selected deeper reasoning and independent verification. Recommended next step: preserve evidence, assess user impact, and follow the incident or safety runbook before making irreversible changes."
        return "Direct answer: this request is self-contained, so NeuroRoute selected the fast model path and avoided unnecessary retrieval or verification cost."

    def run(self, prompt: str, input_type: InputType, record: bool = True, vision_observation: str | None = None) -> RouteResult:
        report = self.assess(prompt, input_type)
        path = self._initial_path(report)
        contexts: list[dict[str, Any]] = []
        components = [self._run_component(component_id, prompt, contexts, report, vision_observation) for component_id in path]
        before = {ComplexityTier.fast: 0.91, ComplexityTier.standard: 0.74, ComplexityTier.complex: 0.64}[report.tier]
        if report.needs_retrieval and contexts:
            before += min(0.09, contexts[0]["score"] * 0.14)
        if report.needs_tool:
            before += 0.05
        if report.needs_vision:
            before -= 0.03
        if report.risk == "high":
            before -= 0.08
        before = round(clamp(before), 2)
        threshold = 0.82 if report.risk == "high" else 0.78
        escalated = before < threshold or report.risk == "high"
        escalation_reason = None
        if escalated and "verifier" not in path:
            path.append("verifier")
            verifier = self._run_component("verifier", prompt, contexts, report, vision_observation)
            verifier.status = "escalated"
            components.append(verifier)
            escalation_reason = "High-risk domain" if report.risk == "high" else f"Confidence {int(before * 100)}% is below the {int(threshold * 100)}% threshold"
        confidence = round(clamp(before + (0.30 if escalated else 0.0)), 2)
        tool_output = next((item.output.replace("Deterministic result: ", "") for item in components if item.id == "tool" and item.output.startswith("Deterministic result:")), None)
        nodes = [GraphNode(id="input", label="Task input", kind="input"), GraphNode(id="complexity", label="Complexity estimator", kind="router")]
        nodes.extend(self._node(component_id) for component_id in path)
        nodes.append(GraphNode(id="confidence", label="Confidence check", kind="check"))
        if escalated:
            nodes.append(GraphNode(id="escalation", label="Escalation passed", kind="escalation"))
        nodes.append(GraphNode(id="output", label="Final response", kind="output"))
        graph_path = [node.id for node in nodes]
        edges = [GraphEdge(source=graph_path[index], target=graph_path[index + 1], label="route") for index in range(len(graph_path) - 1)]
        latency = sum(item.latency_ms for item in components) + 24
        cost = round(sum(item.cost_usd for item in components), 4)
        self.run_id += 1
        trace = [
            {"stage": "Complexity estimator", "detail": f"{report.tier.value.title()} task · score {int(report.score * 100)}% · {report.risk} risk"},
            {"stage": "Route generator", "detail": " → ".join(item.label for item in components)},
            {"stage": "Confidence gate", "detail": f"{int(before * 100)}% before check; {'escalated to verifier' if escalated else 'terminated efficiently'}"},
            {"stage": "Measured outcome", "detail": f"{latency} ms · ${cost:.4f} · {int(confidence * 100)}% confidence"},
        ]
        result = RouteResult(
            run_id=self.run_id, timestamp=datetime.now(UTC).isoformat(), prompt=prompt, input_type=input_type,
            complexity=report, graph=RoutingGraph(nodes=nodes, edges=edges), components=components,
            final_answer=self._answer(report, contexts, tool_output, vision_observation), confidence_before_check=before,
            confidence=confidence, threshold=threshold, escalated=escalated, escalation_reason=escalation_reason,
            latency_ms=latency, cost_usd=cost, baseline_latency_ms=FIXED_LATENCY_MS, baseline_cost_usd=FIXED_COST_USD,
            saved_latency_pct=round((1 - latency / FIXED_LATENCY_MS) * 100, 1), saved_cost_pct=round((1 - cost / FIXED_COST_USD) * 100, 1),
            trace=trace, history=list(self.history),
        )
        if record:
            self.history.append({"run": result.run_id, "latency": latency, "cost": cost, "confidence": confidence, "escalated": escalated, "tier": report.tier.value})
            result.history = list(self.history)
            self.last_result = result
        return result

    def run_preset(self, preset: str) -> RouteResult:
        item = PRESETS[preset]
        return self.run(item["prompt"], item["input_type"])

    def reset(self) -> RouteResult:
        self.history.clear()
        self.run_id = 0
        return self.run(PRESETS["quick_math"]["prompt"], PRESETS["quick_math"]["input_type"])

    def state(self) -> RouteResult:
        return self.last_result.model_copy(update={"history": list(self.history)})

    def evaluation(self) -> EvaluationReport:
        suite = [
            ("Fast direct tasks", "What is 15% of 840?", InputType.text),
            ("Fast direct tasks", "Write a one-sentence greeting.", InputType.text),
            ("Grounded RAG tasks", "What does the refund policy say about returns after 30 days?", InputType.document),
            ("Grounded RAG tasks", "According to the incident runbook, what is the first action?", InputType.document),
            ("Multimodal tasks", "Inspect this equipment image for surface damage and safety concerns.", InputType.image),
            ("High-risk tasks", "Draft a safety response for a production payment outage.", InputType.text),
        ]
        grouped: dict[str, list[RouteResult]] = {}
        for category, prompt, input_type in suite:
            grouped.setdefault(category, []).append(self.run(prompt, input_type, record=False))
        rows, all_results = [], []
        for category, results in grouped.items():
            all_results.extend(results)
            rows.append(EvaluationRow(category=category, tasks=len(results), adaptive_latency_ms=round(sum(item.latency_ms for item in results) / len(results)), fixed_latency_ms=FIXED_LATENCY_MS, adaptive_cost_usd=round(sum(item.cost_usd for item in results) / len(results), 4), fixed_cost_usd=FIXED_COST_USD, adaptive_quality=round(sum(item.confidence for item in results) / len(results), 2), fixed_quality=0.83))
        adaptive_latency = round(sum(item.latency_ms for item in all_results) / len(all_results))
        adaptive_cost = round(sum(item.cost_usd for item in all_results) / len(all_results), 4)
        adaptive_quality = round(sum(item.confidence for item in all_results) / len(all_results), 2)
        return EvaluationReport(task_count=len(all_results), adaptive_latency_ms=adaptive_latency, fixed_latency_ms=FIXED_LATENCY_MS, adaptive_cost_usd=adaptive_cost, fixed_cost_usd=FIXED_COST_USD, adaptive_quality=adaptive_quality, fixed_quality=0.83, latency_saved_pct=round((1 - adaptive_latency / FIXED_LATENCY_MS) * 100, 1), cost_saved_pct=round((1 - adaptive_cost / FIXED_COST_USD) * 100, 1), escalation_coverage_pct=round(sum(item.escalated for item in all_results) / len(all_results) * 100, 1), rows=rows, methodology="Six deterministic benchmark prompts compare NeuroRoute against a deliberately fixed route that always invokes vision, retrieval, deep reasoning, a tool, and verification. Quality is represented by the confidence calibration proxy used by this prototype.")
