from app.models import InputType
from app import reference_catalog
from app.reference_catalog import image_features, match_reference
from app.route_engine import NeuroRouteEngine
from io import BytesIO
from PIL import Image
import json


def test_simple_calculation_uses_fast_model_and_tool() -> None:
    result = NeuroRouteEngine().run_preset("quick_math")
    assert [component.id for component in result.components] == ["fast", "tool"]
    assert "126" in result.final_answer
    assert not result.escalated
    assert result.saved_cost_pct > 90


def test_document_question_selects_retrieval_and_grounded_reasoning() -> None:
    result = NeuroRouteEngine().run_preset("policy_question")
    assert result.complexity.needs_retrieval
    assert [component.id for component in result.components] == ["retrieval", "reasoner"]
    assert "Source:" in result.final_answer


def test_high_risk_request_escalates_to_independent_verifier() -> None:
    result = NeuroRouteEngine().run_preset("high_risk")
    assert result.complexity.risk == "high"
    assert result.escalated
    assert result.components[-1].id == "verifier"
    assert result.confidence > result.confidence_before_check


def test_image_input_selects_visual_component_and_confidence_check() -> None:
    result = NeuroRouteEngine().run("Inspect this image for safety damage.", InputType.image)
    assert result.complexity.needs_vision
    assert result.components[0].id == "vision"
    assert any(node.id == "confidence" for node in result.graph.nodes)


def test_adaptive_benchmark_beats_fixed_pipeline_on_efficiency() -> None:
    report = NeuroRouteEngine().evaluation()
    assert report.task_count >= 6
    assert report.adaptive_latency_ms < report.fixed_latency_ms
    assert report.adaptive_cost_usd < report.fixed_cost_usd
    assert report.adaptive_quality >= report.fixed_quality


def test_curated_reference_match_only_names_a_high_similarity_image(tmp_path, monkeypatch) -> None:
    image = BytesIO()
    Image.new("RGB", (40, 24), color=(220, 160, 30)).save(image, format="PNG")
    raw = image.getvalue()
    catalog_path = tmp_path / "catalog.json"
    catalog_path.write_text(json.dumps({"entries": [{"label": "yellow safety guard", "features": image_features(raw)}]}), encoding="utf-8")
    monkeypatch.setattr(reference_catalog, "CATALOG_PATH", catalog_path)
    monkeypatch.setattr(reference_catalog, "GENERATED_CATALOG_PATH", catalog_path)
    result = match_reference(raw)
    assert result["label"] == "yellow safety guard"
    assert result["confidence"] == 1.0
