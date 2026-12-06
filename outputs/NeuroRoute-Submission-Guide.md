# NeuroRoute — Submission Guide

## Required output checklist

| Expected output | Delivered in the project |
| --- | --- |
| At least 3 components/models | Six visible components: fast model, reasoner, retrieval, tool, vision, verifier |
| Dynamic routing | A per-task generated compute graph |
| Confidence estimation | Before/after confidence, risk-aware threshold, visible gate |
| Cost / latency tracking | Per-component and route-level figures |
| Automatic escalation | Independent verifier for uncertain or high-risk outputs |
| Measurable fixed-pipeline comparison | Six-task evaluation table and CLI benchmark |
| Working prototype | FastAPI dashboard, REST API, Docker, tests |

## Running it

```bat
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 5174 --reload
```

Open `http://127.0.0.1:5174`.

## Best judging sequence

1. Click **Quick math** to prove cheap termination.
2. Click **RAG policy** to prove grounded retrieval.
3. Click **Vision inspection** to prove multimodal routing.
4. Click **High-risk escalation** to prove the verifier activates automatically.
5. Show the evaluation table and say: “Adaptive routing is 53% faster and 56% lower cost than the fixed all-components baseline in this deterministic suite.”

## Verification

```bat
python -m pytest -q
python scripts\run_evaluation.py
```

The project contains eight tests covering fast routing, RAG selection, vision routing, escalation, API contracts, and the efficiency benchmark.
