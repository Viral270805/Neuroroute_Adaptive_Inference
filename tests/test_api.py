import base64
from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image

from app.main import app


client = TestClient(app)


def test_custom_task_returns_a_complete_route_graph() -> None:
    response = client.post("/api/run", json={"prompt": "What is 15% of 840?", "input_type": "text"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["components"][0]["id"] == "fast"
    assert payload["components"][1]["id"] == "tool"
    assert payload["graph"]["nodes"][0]["id"] == "input"
    assert "126" in payload["final_answer"]


def test_high_risk_preset_exposes_escalation_evidence() -> None:
    response = client.post("/api/preset", json={"preset": "high_risk"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["escalated"] is True
    assert payload["components"][-1]["id"] == "verifier"


def test_evaluation_reports_measurable_adaptive_improvement() -> None:
    response = client.get("/api/evaluation")
    assert response.status_code == 200
    payload = response.json()
    assert payload["latency_saved_pct"] > 0
    assert payload["cost_saved_pct"] > 0
    assert len(payload["rows"]) >= 4


def test_image_upload_returns_real_local_diagnostics_without_key(monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    buffer = BytesIO()
    Image.new("RGB", (16, 12), color=(40, 100, 180)).save(buffer, format="PNG")
    image = base64.b64encode(buffer.getvalue()).decode()
    response = client.post("/api/vision/analyze", json={
        "prompt": "Inspect this uploaded image.",
        "image_data_url": f"data:image/png;base64,{image}",
    })
    assert response.status_code == 200
    payload = response.json()
    assert payload["vision"]["provider"] == "local_diagnostics"
    assert "16 × 12px" in payload["vision"]["summary"]
    assert payload["route"]["input_type"] == "image"
    assert payload["route"]["components"][0]["id"] == "vision"
